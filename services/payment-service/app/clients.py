"""Resilient HTTP client for booking-service (ST-16, ST-17, ST-18, ST-46)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import httpx
import pybreaker
import structlog
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.exceptions import DomainError
from app.logging_config import get_correlation_id

logger = structlog.get_logger(__name__)


class UpstreamRetryableError(Exception):
    """Raised on transient 5xx responses from booking-service."""


@dataclass(frozen=True)
class BookingSnapshot:
    booking_id: str
    customer_id: str
    status: str
    total_amount: Decimal
    currency: str


class BookingClientProtocol(Protocol):
    def get_booking(self, booking_id: str) -> BookingSnapshot: ...

    def confirm_booking(self, booking_id: str) -> None: ...

    def fail_payment_booking(self, booking_id: str) -> None: ...


booking_circuit_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=30,
    name="booking-service-client",
)


class BookingServiceClient:
    """Calls booking-service internal routes with timeouts, GET retries, and circuit breaker."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"X-Internal-Token": get_settings().internal_service_token}
        corr_id = get_correlation_id()
        if corr_id:
            headers["X-Correlation-Id"] = corr_id
        return headers

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.05, min=0.05, max=0.4),
        retry=retry_if_exception_type(
            (httpx.TimeoutException, httpx.ConnectError, UpstreamRetryableError)
        ),
        reraise=True,
    )
    def _get_booking_with_retry(self, booking_id: str) -> dict[str, object]:
        settings = get_settings()
        url = f"{settings.booking_service_url.rstrip('/')}/internal/bookings/{booking_id}"
        timeout = httpx.Timeout(settings.http_timeout_seconds)
        with httpx.Client(timeout=timeout, transport=self._transport) as client:
            resp = client.get(url, headers=self._headers())
        if resp.status_code == 404:
            raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
        if resp.status_code >= 500:
            raise UpstreamRetryableError(f"booking-service returned {resp.status_code}")
        resp.raise_for_status()
        return dict(resp.json())

    def get_booking(self, booking_id: str) -> BookingSnapshot:
        try:
            data = booking_circuit_breaker.call(self._get_booking_with_retry, booking_id)
        except DomainError:
            raise
        except (pybreaker.CircuitBreakerError, httpx.HTTPError, UpstreamRetryableError) as exc:
            logger.warning("booking_service_unavailable", error=type(exc).__name__)
            raise DomainError(
                503,
                "BOOKING_SERVICE_UNAVAILABLE",
                "Booking service is temporarily unavailable.",
            ) from exc

        return BookingSnapshot(
            booking_id=str(data["id"]),
            customer_id=str(data["customer_id"]),
            status=str(data["status"]),
            total_amount=Decimal(str(data["total_amount"])),
            currency=str(data["currency"]),
        )

    def _post_booking_action(self, booking_id: str, action: str) -> None:
        settings = get_settings()
        url = f"{settings.booking_service_url.rstrip('/')}/internal/bookings/{booking_id}/{action}"
        timeout = httpx.Timeout(settings.http_timeout_seconds)
        with httpx.Client(timeout=timeout, transport=self._transport) as client:
            resp = client.post(url, headers=self._headers())
        if resp.status_code == 409:
            body = resp.json()
            raise DomainError(
                409,
                str(body.get("error_code", "BOOKING_CONFLICT")),
                str(body.get("message", "Booking state conflict.")),
            )
        if resp.status_code == 404:
            raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
        resp.raise_for_status()

    def confirm_booking(self, booking_id: str) -> None:
        try:
            booking_circuit_breaker.call(self._post_booking_action, booking_id, "confirm")
        except DomainError:
            raise
        except (pybreaker.CircuitBreakerError, httpx.HTTPError) as exc:
            logger.error("booking_confirm_failed", booking_id=booking_id, error=type(exc).__name__)
            raise DomainError(
                503,
                "BOOKING_SERVICE_UNAVAILABLE",
                "Failed to confirm booking with booking service.",
            ) from exc

    def fail_payment_booking(self, booking_id: str) -> None:
        try:
            booking_circuit_breaker.call(self._post_booking_action, booking_id, "fail-payment")
        except DomainError:
            raise
        except (pybreaker.CircuitBreakerError, httpx.HTTPError) as exc:
            logger.error(
                "booking_fail_payment_failed", booking_id=booking_id, error=type(exc).__name__
            )
            raise DomainError(
                503,
                "BOOKING_SERVICE_UNAVAILABLE",
                "Failed to notify booking service of payment failure.",
            ) from exc
