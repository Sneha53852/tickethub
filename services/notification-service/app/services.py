"""Business logic layer for notification-service (ST-20, ST-57, ST-58)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import Principal
from app.exceptions import DomainError
from app.logging_config import set_correlation_id
from app.metrics import NOTIFICATIONS_TOTAL
from app.models import Notification, NotificationStatus, ProcessedEvent
from app.senders import NotificationSender, get_notification_sender

logger = structlog.get_logger(__name__)


class NotificationService:
    def __init__(self, sender: NotificationSender | None = None) -> None:
        self.sender = sender or get_notification_sender()

    def process_booking_confirmed(self, db: Session, event: dict[str, Any]) -> Notification | None:
        event_id = str(event["event_id"])
        booking_id = str(event["booking_id"])
        customer_id = str(event["customer_id"])
        correlation_id = str(event.get("correlation_id") or "")
        if correlation_id:
            set_correlation_id(correlation_id)

        existing = db.scalar(select(ProcessedEvent).where(ProcessedEvent.event_id == event_id))
        if existing is not None:
            logger.info(
                "duplicate_event_suppressed",
                event_id=event_id,
                booking_id=booking_id,
            )
            return None

        seats = event.get("seats", [])
        seat_labels = ", ".join(str(s.get("seat_label", s.get("seat_id"))) for s in seats)
        total_amount = event.get("total_amount", "0.00")
        currency = event.get("currency", "INR")

        recipient = f"{customer_id}@tickethub.local"
        subject = f"TicketHub Booking Confirmed: {booking_id[:8]}"
        body = (
            f"Your booking {booking_id} is CONFIRMED.\n"
            f"Seats: {seat_labels}\n"
            f"Total Amount: {total_amount} {currency}\n"
        )

        db.add(
            ProcessedEvent(
                event_id=event_id, event_type=str(event.get("event_type", "BookingConfirmed"))
            )
        )
        notification = Notification(
            booking_id=booking_id,
            customer_id=customer_id,
            channel=self.sender.channel,
            recipient=recipient,
            subject=subject,
            body=body,
            status=NotificationStatus.PENDING,
        )
        db.add(notification)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            logger.info("duplicate_event_suppressed_race", event_id=event_id, booking_id=booking_id)
            return None

        try:
            provider_ref = self.sender.send(
                recipient=recipient,
                subject=subject,
                body=body,
                booking_id=booking_id,
            )
            notification.status = NotificationStatus.SENT
            notification.provider_reference = provider_ref
            notification.sent_at = datetime.now(UTC)
        except Exception as exc:
            notification.status = NotificationStatus.FAILED
            notification.error_message = str(exc)[:500]
            logger.error(
                "notification_delivery_failed",
                booking_id=booking_id,
                error=type(exc).__name__,
            )

        db.commit()
        db.refresh(notification)
        NOTIFICATIONS_TOTAL.labels(status=notification.status, channel=notification.channel).inc()
        return notification

    def list_notifications(
        self,
        db: Session,
        principal: Principal,
        booking_id: str | None = None,
    ) -> list[Notification]:
        stmt = select(Notification).order_by(Notification.created_at.desc())
        if not principal.has_role("ADMIN"):
            stmt = stmt.where(Notification.customer_id == principal.user_id)
        if booking_id is not None:
            stmt = stmt.where(Notification.booking_id == booking_id)
        return list(db.scalars(stmt).all())

    def get_notification_for_principal(
        self, db: Session, notification_id: str, principal: Principal
    ) -> Notification:
        notification = db.scalar(select(Notification).where(Notification.id == notification_id))
        if notification is None:
            raise DomainError(
                404, "NOTIFICATION_NOT_FOUND", f"Notification {notification_id} was not found."
            )
        if notification.customer_id != principal.user_id and not principal.has_role("ADMIN"):
            raise DomainError(
                403, "FORBIDDEN", "You cannot access another customer's notification."
            )
        return notification
