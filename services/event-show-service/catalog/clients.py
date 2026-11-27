"""Resilient HTTP client for booking-service (ST-16, ST-17, ST-18)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import httpx
import pybreaker
import structlog
from django.conf import settings
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from core.logging import get_correlation_id

logger = structlog.get_logger(__name__)


class UpstreamRetryableError(Exception):
    """Raised on transient 5xx responses from upstream."""


@dataclass(frozen=True)
class SeatStatesResult:
    seat_states: dict[str, str]
    degraded: bool = False


booking_circuit_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=30,
    name="booking-service-seat-states",
)


class BookingServiceClient:
    """Fetches live seat reservation states from booking-service."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"X-Internal-Token": settings.INTERNAL_SERVICE_TOKEN}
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
    def _fetch_seat_states_with_retry(self, show_id: UUID) -> dict[str, str]:
        timeout = httpx.Timeout(settings.HTTP_TIMEOUT_SECONDS)
        url = f"{settings.BOOKING_SERVICE_URL.rstrip('/')}/internal/shows/{show_id}/seat-states"
        with httpx.Client(timeout=timeout, transport=self._transport) as client:
            resp = client.get(url, headers=self._headers())
        if resp.status_code >= 500:
            raise UpstreamRetryableError(f"booking-service returned {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        return dict(data.get("seat_states", {}))

    def get_seat_states(self, show_id: UUID) -> SeatStatesResult:
        try:
            seat_states = booking_circuit_breaker.call(self._fetch_seat_states_with_retry, show_id)
            return SeatStatesResult(seat_states=seat_states, degraded=False)
        except (pybreaker.CircuitBreakerError, httpx.HTTPError, UpstreamRetryableError) as exc:
            logger.warning(
                "booking_service_seat_states_fallback",
                show_id=str(show_id),
                error=type(exc).__name__,
                circuit_state=str(booking_circuit_breaker.current_state),
            )
            return SeatStatesResult(seat_states={}, degraded=True)
