"""Repository layer for payment-service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Payment, PaymentStatus, WebhookEvent


class PaymentRepository:
    @staticmethod
    def get_payment(db: Session, payment_id: str) -> Payment | None:
        return db.scalar(select(Payment).where(Payment.id == payment_id))

    @staticmethod
    def get_by_order_id(db: Session, provider_order_id: str) -> Payment | None:
        return db.scalar(select(Payment).where(Payment.provider_order_id == provider_order_id))

    @staticmethod
    def find_active_or_succeeded_for_booking(db: Session, booking_id: str) -> Payment | None:
        stmt = select(Payment).where(
            Payment.booking_id == booking_id,
            Payment.status.in_(
                [PaymentStatus.INITIATED, PaymentStatus.PENDING, PaymentStatus.SUCCESS]
            ),
        )
        return db.scalar(stmt)

    @staticmethod
    def get_webhook_event(db: Session, event_id: str) -> WebhookEvent | None:
        return db.scalar(select(WebhookEvent).where(WebhookEvent.event_id == event_id))
