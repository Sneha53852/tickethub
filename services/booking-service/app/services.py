"""Business logic layer for booking-service."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import Principal
from app.clients import CatalogClientProtocol, EventShowClient
from app.config import get_settings
from app.exceptions import DomainError
from app.kafka_producer import EventPublisher, get_event_publisher
from app.logging_config import get_correlation_id
from app.metrics import BOOKINGS_CONFIRMED_TOTAL, BOOKINGS_CREATED_TOTAL, BOOKINGS_EXPIRED_TOTAL
from app.models import Booking, BookingStatus
from app.repositories import BookingRepository
from app.schemas import BookingDTO

logger = structlog.get_logger(__name__)


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _compute_request_hash(show_id: UUID, seat_ids: list[UUID]) -> str:
    canonical = json.dumps(
        {
            "show_id": str(show_id),
            "seat_ids": sorted(str(s) for s in seat_ids),
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class BookingService:
    def __init__(
        self,
        catalog_client: CatalogClientProtocol | None = None,
        event_publisher: EventPublisher | None = None,
    ) -> None:
        self.catalog_client = catalog_client or EventShowClient()
        self.event_publisher = event_publisher or get_event_publisher()

    def reserve_seats(
        self,
        db: Session,
        *,
        principal: Principal,
        show_id: UUID,
        seat_ids: list[UUID],
        idempotency_key: str,
    ) -> tuple[dict[str, Any], int]:
        if not idempotency_key or not idempotency_key.strip():
            raise DomainError(
                400,
                "MISSING_IDEMPOTENCY_KEY",
                "Idempotency-Key header is required for booking creation.",
            )

        unique_seat_ids = list(dict.fromkeys(str(s) for s in seat_ids))
        if len(unique_seat_ids) != len(seat_ids):
            raise DomainError(
                400,
                "DUPLICATE_SEAT_IDS_IN_REQUEST",
                "Duplicate seat IDs are not allowed in a single booking request.",
            )

        req_hash = _compute_request_hash(show_id, seat_ids)
        existing_idem = BookingRepository.get_idempotency_record(
            db, principal.user_id, idempotency_key
        )
        if existing_idem is not None:
            if existing_idem.request_hash != req_hash:
                raise DomainError(
                    409,
                    "IDEMPOTENCY_KEY_CONFLICT",
                    "Idempotency-Key was already used with a different booking payload.",
                )
            return dict(existing_idem.response_body), existing_idem.response_status

        show = self.catalog_client.get_show(show_id)
        if show.event_status != "PUBLISHED" or show.status != "OPEN":
            raise DomainError(
                422,
                "SHOW_NOT_BOOKABLE",
                "Show must be OPEN and its Event must be PUBLISHED to reserve seats.",
                details={"show_status": show.status, "event_status": show.event_status},
            )

        venue_seats = self.catalog_client.get_venue_seats(show.venue_id)
        missing_seats = [sid for sid in unique_seat_ids if sid not in venue_seats]
        if missing_seats:
            raise DomainError(
                400,
                "INVALID_SEAT_SELECTION",
                "One or more selected seats do not belong to the show's venue.",
                details={"invalid_seat_ids": missing_seats},
            )

        unit_price = show.ticket_price.quantize(Decimal("0.01"))
        total_amount = (unit_price * len(unique_seat_ids)).quantize(Decimal("0.01"))
        seat_items = [(sid, venue_seats[sid].label, unit_price) for sid in unique_seat_ids]

        settings = get_settings()
        expires_at = datetime.now(UTC) + timedelta(seconds=settings.booking_ttl_seconds)

        try:
            conflicts = BookingRepository.find_active_seats_for_update(
                db, str(show_id), unique_seat_ids
            )
            if conflicts:
                raise DomainError(
                    409,
                    "SEAT_ALREADY_RESERVED",
                    "One or more requested seats are already reserved or booked.",
                    details={"seat_ids": [c.seat_id for c in conflicts]},
                )

            booking = BookingRepository.create_booking_with_seats(
                db,
                customer_id=principal.user_id,
                show_id=str(show_id),
                total_amount=total_amount,
                currency=show.currency,
                seat_items=seat_items,
                expires_at=expires_at,
            )
            db.refresh(booking)
            dto_dict = BookingDTO.model_validate(booking).model_dump(mode="json")

            BookingRepository.save_idempotency_record(
                db,
                customer_id=principal.user_id,
                idempotency_key=idempotency_key,
                request_hash=req_hash,
                booking_id=booking.id,
                response_status=201,
                response_body=dto_dict,
            )
            db.commit()
        except DomainError:
            db.rollback()
            raise
        except IntegrityError as exc:
            db.rollback()
            # Concurrent idempotency replay or concurrent seat conflict
            recheck_idem = BookingRepository.get_idempotency_record(
                db, principal.user_id, idempotency_key
            )
            if recheck_idem is not None and recheck_idem.request_hash == req_hash:
                return dict(recheck_idem.response_body), recheck_idem.response_status
            raise DomainError(
                409,
                "SEAT_ALREADY_RESERVED",
                "One or more requested seats are already reserved or booked.",
            ) from exc

        BOOKINGS_CREATED_TOTAL.inc()
        logger.info(
            "booking_reserved",
            booking_id=booking.id,
            show_id=booking.show_id,
            seat_count=booking.seat_count,
            total_amount=str(booking.total_amount),
        )
        return dto_dict, 201

    def get_booking_for_principal(
        self, db: Session, booking_id: str, principal: Principal
    ) -> Booking:
        booking = BookingRepository.get_booking(db, booking_id)
        if booking is None:
            raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
        if booking.customer_id != principal.user_id and not principal.has_role("ADMIN"):
            raise DomainError(403, "FORBIDDEN", "You cannot access another customer's booking.")
        return booking

    def cancel_booking(self, db: Session, booking_id: str, principal: Principal) -> Booking:
        booking = BookingRepository.get_booking(db, booking_id, for_update=True)
        if booking is None:
            raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
        if booking.customer_id != principal.user_id and not principal.has_role("ADMIN"):
            raise DomainError(403, "FORBIDDEN", "You cannot cancel another customer's booking.")
        if booking.status == BookingStatus.CONFIRMED:
            raise DomainError(
                409,
                "CANNOT_CANCEL_CONFIRMED_BOOKING",
                "Confirmed bookings cannot be cancelled in Phase 1.",
            )
        if booking.status != BookingStatus.PENDING_PAYMENT:
            raise DomainError(
                422,
                "INVALID_BOOKING_STATE",
                f"Cannot cancel booking in status {booking.status}.",
            )
        booking.status = BookingStatus.CANCELLED
        BookingRepository.release_seats_for_booking(db, booking.id)
        db.commit()
        db.refresh(booking)
        logger.info("booking_cancelled", booking_id=booking.id)
        return booking

    def confirm_booking(self, db: Session, booking_id: str) -> Booking:
        booking = BookingRepository.get_booking(db, booking_id, for_update=True)
        if booking is None:
            raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
        if booking.status == BookingStatus.CONFIRMED:
            return booking
        now = datetime.now(UTC)
        if (
            booking.status == BookingStatus.PENDING_PAYMENT
            and _normalize_utc(booking.expires_at) <= now
        ):
            booking.status = BookingStatus.EXPIRED
            BookingRepository.release_seats_for_booking(db, booking.id)
            db.commit()
            BOOKINGS_EXPIRED_TOTAL.inc()
            raise DomainError(
                409,
                "BOOKING_EXPIRED",
                "Booking reservation expired before payment confirmation.",
            )
        if booking.status != BookingStatus.PENDING_PAYMENT:
            raise DomainError(
                409,
                "INVALID_BOOKING_STATE",
                f"Cannot confirm booking in status {booking.status}.",
            )

        booking.status = BookingStatus.CONFIRMED
        BookingRepository.mark_seats_booked_for_booking(db, booking.id)
        db.commit()
        db.refresh(booking)
        BOOKINGS_CONFIRMED_TOTAL.inc()

        event_payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "BookingConfirmed",
            "booking_id": booking.id,
            "customer_id": booking.customer_id,
            "show_id": booking.show_id,
            "seats": [
                {
                    "seat_id": s.seat_id,
                    "seat_label": s.seat_label,
                    "unit_price": str(s.unit_price),
                }
                for s in booking.seats
            ],
            "total_amount": str(booking.total_amount),
            "currency": booking.currency,
            "correlation_id": get_correlation_id(),
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }
        self.event_publisher.publish_booking_confirmed(event_payload)
        logger.info("booking_confirmed", booking_id=booking.id)
        return booking

    def fail_payment_booking(self, db: Session, booking_id: str) -> Booking:
        booking = BookingRepository.get_booking(db, booking_id, for_update=True)
        if booking is None:
            raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
        if booking.status == BookingStatus.PAYMENT_FAILED:
            return booking
        if booking.status != BookingStatus.PENDING_PAYMENT:
            raise DomainError(
                409,
                "INVALID_BOOKING_STATE",
                f"Cannot mark payment failed for booking in status {booking.status}.",
            )
        booking.status = BookingStatus.PAYMENT_FAILED
        BookingRepository.release_seats_for_booking(db, booking.id)
        db.commit()
        db.refresh(booking)
        logger.info("booking_payment_failed", booking_id=booking.id)
        return booking


def expire_overdue_bookings(db: Session, now: datetime | None = None) -> int:
    """Transition expired PENDING_PAYMENT bookings to EXPIRED and release their seats."""
    cutoff = now or datetime.now(UTC)
    overdue = BookingRepository.list_overdue_pending_bookings(db, cutoff)
    count = 0
    for booking in overdue:
        booking.status = BookingStatus.EXPIRED
        BookingRepository.release_seats_for_booking(db, booking.id)
        count += 1
    if count:
        db.commit()
        BOOKINGS_EXPIRED_TOTAL.inc(count)
        logger.info("bookings_expired_batch", expired_count=count)
    return count
