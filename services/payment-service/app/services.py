"""Business logic layer for payment-service."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import Principal
from app.clients import BookingClientProtocol, BookingServiceClient
from app.exceptions import DomainError
from app.metrics import PAYMENTS_TOTAL
from app.models import Payment, PaymentStatus, WebhookEvent
from app.providers import PaymentProvider, get_payment_provider, verify_razorpay_signature
from app.repositories import PaymentRepository

logger = structlog.get_logger(__name__)


class PaymentService:
    def __init__(
        self,
        booking_client: BookingClientProtocol | None = None,
        provider: PaymentProvider | None = None,
    ) -> None:
        self.booking_client = booking_client or BookingServiceClient()
        self.provider = provider or get_payment_provider()

    def initiate_payment(
        self,
        db: Session,
        *,
        principal: Principal,
        booking_id: str,
        simulate_outcome: str | None = None,
    ) -> Payment:
        booking = self.booking_client.get_booking(booking_id)
        if booking.customer_id != principal.user_id and not principal.has_role("ADMIN"):
            raise DomainError(403, "FORBIDDEN", "You cannot pay for another customer's booking.")
        if booking.status != "PENDING_PAYMENT":
            raise DomainError(
                409,
                "BOOKING_NOT_PAYABLE",
                f"Booking cannot be paid in status {booking.status}.",
                details={"booking_status": booking.status},
            )

        existing = PaymentRepository.find_active_or_succeeded_for_booking(db, booking_id)
        if existing is not None:
            raise DomainError(
                409,
                "PAYMENT_ALREADY_EXISTS",
                "An active or completed payment already exists for this booking.",
                details={"payment_id": existing.id, "status": existing.status},
            )

        payment = Payment(
            booking_id=booking_id,
            customer_id=booking.customer_id,
            amount=booking.total_amount,
            currency=booking.currency,
            provider=self.provider.name,
            status=PaymentStatus.INITIATED,
        )
        db.add(payment)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DomainError(
                409,
                "PAYMENT_ALREADY_EXISTS",
                "An active or completed payment already exists for this booking.",
            ) from exc

        db.refresh(payment)

        try:
            result = self.provider.initiate_payment(
                payment_id=payment.id,
                booking_id=booking_id,
                amount=payment.amount,
                currency=payment.currency,
                simulate_outcome=simulate_outcome,
            )
        except DomainError:
            payment.status = PaymentStatus.FAILED
            payment.failure_reason = "PAYMENT_GATEWAY_UNAVAILABLE"
            db.commit()
            raise

        payment.provider_order_id = result.provider_order_id
        payment.provider_payment_id = result.provider_payment_id
        payment.failure_reason = result.failure_reason

        if result.status == PaymentStatus.PENDING:
            payment.status = PaymentStatus.PENDING
            db.commit()
            db.refresh(payment)
            PAYMENTS_TOTAL.labels(status=payment.status, provider=payment.provider).inc()
            return payment

        if result.status == PaymentStatus.SUCCESS:
            try:
                self.booking_client.confirm_booking(booking_id)
            except DomainError as exc:
                payment.status = PaymentStatus.FAILED
                payment.failure_reason = exc.error_code
                db.commit()
                PAYMENTS_TOTAL.labels(status=payment.status, provider=payment.provider).inc()
                raise
            payment.status = PaymentStatus.SUCCESS
            db.commit()
            db.refresh(payment)
            PAYMENTS_TOTAL.labels(status=payment.status, provider=payment.provider).inc()
            logger.info("payment_succeeded", payment_id=payment.id, booking_id=booking_id)
            return payment

        payment.status = PaymentStatus.FAILED
        db.commit()
        db.refresh(payment)
        PAYMENTS_TOTAL.labels(status=payment.status, provider=payment.provider).inc()
        self.booking_client.fail_payment_booking(booking_id)
        logger.info("payment_failed", payment_id=payment.id, booking_id=booking_id)
        return payment

    def get_payment_for_principal(
        self, db: Session, payment_id: str, principal: Principal
    ) -> Payment:
        payment = PaymentRepository.get_payment(db, payment_id)
        if payment is None:
            raise DomainError(404, "PAYMENT_NOT_FOUND", f"Payment {payment_id} was not found.")
        if payment.customer_id != principal.user_id and not principal.has_role("ADMIN"):
            raise DomainError(403, "FORBIDDEN", "You cannot access another customer's payment.")
        return payment

    def handle_razorpay_webhook(
        self,
        db: Session,
        *,
        raw_body: bytes,
        signature: str | None,
        event_id: str | None,
    ) -> dict[str, Any]:
        verify_razorpay_signature(raw_body, signature)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DomainError(400, "INVALID_WEBHOOK_PAYLOAD", "Malformed JSON payload.") from exc

        resolved_event_id = (event_id or str(payload.get("event_id") or "")).strip()
        if not resolved_event_id:
            raise DomainError(
                400, "MISSING_WEBHOOK_EVENT_ID", "x-razorpay-event-id header is required."
            )

        existing_evt = PaymentRepository.get_webhook_event(db, resolved_event_id)
        if existing_evt is not None:
            return {
                "status": "duplicate_ignored",
                "event_id": resolved_event_id,
                "payment_id": None,
            }

        payload_hash = hashlib.sha256(raw_body).hexdigest()
        event_name = str(payload.get("event", ""))
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        order_id = str(payment_entity.get("order_id", ""))
        provider_payment_id = str(payment_entity.get("id", "")) or None

        payment = PaymentRepository.get_by_order_id(db, order_id) if order_id else None
        if payment is None:
            raise DomainError(
                404, "PAYMENT_NOT_FOUND", f"No payment found for order_id '{order_id}'."
            )

        if payment.status in (PaymentStatus.SUCCESS, PaymentStatus.FAILED):
            db.add(
                WebhookEvent(
                    provider="razorpay",
                    event_id=resolved_event_id,
                    payload_hash=payload_hash,
                    status="IGNORED_ALREADY_FINAL",
                )
            )
            db.commit()
            return {
                "status": "already_finalized",
                "event_id": resolved_event_id,
                "payment_id": payment.id,
            }

        if event_name == "payment.captured":
            try:
                self.booking_client.confirm_booking(payment.booking_id)
            except DomainError as exc:
                payment.status = PaymentStatus.FAILED
                payment.failure_reason = exc.error_code
                db.add(
                    WebhookEvent(
                        provider="razorpay",
                        event_id=resolved_event_id,
                        payload_hash=payload_hash,
                        status="PROCESSED_EXPIRED",
                    )
                )
                db.commit()
                raise
            payment.status = PaymentStatus.SUCCESS
            payment.provider_payment_id = provider_payment_id
        elif event_name == "payment.failed":
            payment.status = PaymentStatus.FAILED
            payment.provider_payment_id = provider_payment_id
            payment.failure_reason = str(
                payment_entity.get("error_description") or "Payment failed"
            )
            self.booking_client.fail_payment_booking(payment.booking_id)
        else:
            raise DomainError(
                400, "UNSUPPORTED_WEBHOOK_EVENT", f"Unsupported webhook event '{event_name}'."
            )

        db.add(
            WebhookEvent(
                provider="razorpay",
                event_id=resolved_event_id,
                payload_hash=payload_hash,
                status="PROCESSED",
            )
        )
        db.commit()
        PAYMENTS_TOTAL.labels(status=payment.status, provider=payment.provider).inc()
        logger.info(
            "webhook_processed",
            payment_id=payment.id,
            booking_id=payment.booking_id,
            event_name=event_name,
        )
        return {"status": "processed", "event_id": resolved_event_id, "payment_id": payment.id}
