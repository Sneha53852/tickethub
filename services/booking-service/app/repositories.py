"""Repository layer for booking-service."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.models import Booking, BookingSeat, BookingSeatStatus, BookingStatus, IdempotencyRecord


class BookingRepository:
    @staticmethod
    def get_idempotency_record(
        db: Session, customer_id: str, idempotency_key: str
    ) -> IdempotencyRecord | None:
        stmt = select(IdempotencyRecord).where(
            IdempotencyRecord.customer_id == customer_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
        return db.scalar(stmt)

    @staticmethod
    def find_active_seats_for_update(
        db: Session, show_id: str, seat_ids: list[str]
    ) -> list[BookingSeat]:
        stmt = select(BookingSeat).where(
            BookingSeat.show_id == show_id,
            BookingSeat.seat_id.in_(seat_ids),
            BookingSeat.status.in_([BookingSeatStatus.RESERVED, BookingSeatStatus.BOOKED]),
        )
        if db.bind is not None and db.bind.dialect.name != "sqlite":
            stmt = stmt.with_for_update()
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_booking(db: Session, booking_id: str, *, for_update: bool = False) -> Booking | None:
        stmt = select(Booking).options(selectinload(Booking.seats)).where(Booking.id == booking_id)
        if for_update and db.bind is not None and db.bind.dialect.name != "sqlite":
            stmt = stmt.with_for_update()
        return db.scalar(stmt)

    @staticmethod
    def get_active_seat_states(db: Session, show_id: str) -> dict[str, str]:
        stmt = select(BookingSeat.seat_id, BookingSeat.status).where(
            BookingSeat.show_id == show_id,
            BookingSeat.status.in_([BookingSeatStatus.RESERVED, BookingSeatStatus.BOOKED]),
        )
        rows = db.execute(stmt).all()
        return {str(seat_id): str(status) for seat_id, status in rows}

    @staticmethod
    def create_booking_with_seats(
        db: Session,
        *,
        customer_id: str,
        show_id: str,
        total_amount: Decimal,
        currency: str,
        seat_items: list[tuple[str, str, Decimal]],
        expires_at: datetime,
    ) -> Booking:
        booking = Booking(
            customer_id=customer_id,
            show_id=show_id,
            status=BookingStatus.PENDING_PAYMENT,
            total_amount=total_amount,
            currency=currency,
            seat_count=len(seat_items),
            expires_at=expires_at,
        )
        db.add(booking)
        db.flush()

        for seat_id, seat_label, unit_price in seat_items:
            db.add(
                BookingSeat(
                    booking_id=booking.id,
                    show_id=show_id,
                    seat_id=seat_id,
                    seat_label=seat_label,
                    unit_price=unit_price,
                    status=BookingSeatStatus.RESERVED,
                )
            )
        db.flush()
        return booking

    @staticmethod
    def save_idempotency_record(
        db: Session,
        *,
        customer_id: str,
        idempotency_key: str,
        request_hash: str,
        booking_id: str,
        response_status: int,
        response_body: dict[str, object],
    ) -> IdempotencyRecord:
        rec = IdempotencyRecord(
            customer_id=customer_id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            booking_id=booking_id,
            response_status=response_status,
            response_body=response_body,
        )
        db.add(rec)
        return rec

    @staticmethod
    def list_overdue_pending_bookings(db: Session, now: datetime) -> list[Booking]:
        stmt = (
            select(Booking)
            .options(selectinload(Booking.seats))
            .where(
                Booking.status == BookingStatus.PENDING_PAYMENT,
                Booking.expires_at <= now,
            )
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def release_seats_for_booking(db: Session, booking_id: str) -> None:
        db.execute(
            update(BookingSeat)
            .where(BookingSeat.booking_id == booking_id)
            .values(status=BookingSeatStatus.RELEASED)
        )

    @staticmethod
    def mark_seats_booked_for_booking(db: Session, booking_id: str) -> None:
        db.execute(
            update(BookingSeat)
            .where(BookingSeat.booking_id == booking_id)
            .values(status=BookingSeatStatus.BOOKED)
        )
