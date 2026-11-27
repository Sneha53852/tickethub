"""Pluggable PaymentProvider implementations (ST-22, ST-23, ST-54)."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import httpx
import pybreaker

from app.config import get_settings
from app.exceptions import DomainError


@dataclass(frozen=True)
class ProviderResult:
    provider: str
    status: str  # PENDING | SUCCESS | FAILED
    provider_order_id: str | None = None
    provider_payment_id: str | None = None
    failure_reason: str | None = None


class PaymentProvider(Protocol):
    name: str

    def initiate_payment(
        self,
        *,
        payment_id: str,
        booking_id: str,
        amount: Decimal,
        currency: str,
        simulate_outcome: str | None = None,
    ) -> ProviderResult: ...


razorpay_circuit_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=30,
    name="razorpay-gateway",
)


class SimulatedPaymentProvider:
    """Controllable simulated provider returning SUCCESS or FAILED."""

    name = "simulated"

    def initiate_payment(
        self,
        *,
        payment_id: str,
        booking_id: str,
        amount: Decimal,
        currency: str,
        simulate_outcome: str | None = None,
    ) -> ProviderResult:
        outcome = (simulate_outcome or get_settings().simulated_default_outcome).upper()
        if outcome == "FAILED":
            return ProviderResult(
                provider=self.name,
                status="FAILED",
                provider_order_id=f"sim_order_{payment_id[:8]}",
                failure_reason="Simulated payment declined",
            )
        return ProviderResult(
            provider=self.name,
            status="SUCCESS",
            provider_order_id=f"sim_order_{payment_id[:8]}",
            provider_payment_id=f"sim_pay_{uuid.uuid4().hex[:12]}",
        )


class RazorpaySandboxProvider:
    """Razorpay test-mode Orders API integration (never retried blindly on POST)."""

    name = "razorpay"

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def _create_order(
        self,
        *,
        payment_id: str,
        booking_id: str,
        amount: Decimal,
        currency: str,
    ) -> str:
        settings = get_settings()
        amount_subunits = int((amount * 100).quantize(Decimal("1")))
        url = f"{settings.razorpay_api_base_url.rstrip('/')}/orders"
        timeout = httpx.Timeout(settings.http_timeout_seconds)
        with httpx.Client(
            timeout=timeout,
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            transport=self._transport,
        ) as client:
            resp = client.post(
                url,
                json={
                    "amount": amount_subunits,
                    "currency": currency,
                    "receipt": booking_id,
                    "notes": {"payment_id": payment_id, "booking_id": booking_id},
                },
            )
        resp.raise_for_status()
        data = resp.json()
        return str(data["id"])

    def initiate_payment(
        self,
        *,
        payment_id: str,
        booking_id: str,
        amount: Decimal,
        currency: str,
        simulate_outcome: str | None = None,
    ) -> ProviderResult:
        try:
            order_id = razorpay_circuit_breaker.call(
                self._create_order,
                payment_id=payment_id,
                booking_id=booking_id,
                amount=amount,
                currency=currency,
            )
        except (pybreaker.CircuitBreakerError, httpx.HTTPError) as exc:
            raise DomainError(
                503,
                "PAYMENT_GATEWAY_UNAVAILABLE",
                "Payment gateway is temporarily unavailable.",
            ) from exc

        return ProviderResult(
            provider=self.name,
            status="PENDING",
            provider_order_id=order_id,
        )


def verify_razorpay_signature(raw_body: bytes, signature: str | None) -> None:
    if not signature:
        raise DomainError(401, "INVALID_WEBHOOK_SIGNATURE", "Missing webhook signature header.")
    secret = get_settings().razorpay_webhook_secret.encode("utf-8")
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.strip()):
        raise DomainError(
            401, "INVALID_WEBHOOK_SIGNATURE", "Webhook signature verification failed."
        )


def get_payment_provider() -> PaymentProvider:
    provider_name = get_settings().payment_provider.lower()
    if provider_name == "razorpay":
        return RazorpaySandboxProvider()
    return SimulatedPaymentProvider()
