"""Resilient HTTP client for event-show-service (ST-10, ST-16, ST-17, ST-18)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

import httpx
import pybreaker
import structlog
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.exceptions import DomainError
from app.logging_config import get_correlation_id

logger = structlog.get_logger(__name__)


class UpstreamRetryableError(Exception):
    """Raised on transient 5xx responses from event-show-service."""


@dataclass(frozen=True)
class ShowDetails:
    show_id: str
    event_id: str
    event_status: str
    venue_id: str
    status: str
    ticket_price: Decimal
    currency: str


@dataclass(frozen=True)
class VenueSeatInfo:
    seat_id: str
    row: str
    seat_number: int
    label: str
    category: str


class CatalogClientProtocol(Protocol):
    def get_show(self, show_id: UUID) -> ShowDetails: ...

    def get_venue_seats(self, venue_id: str) -> dict[str, VenueSeatInfo]: ...


catalog_circuit_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=30,
    name="event-show-service",
)


class EventShowClient:
    """Fetches show pricing/status and venue seat layouts from event-show-service."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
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
    def _get_json(self, path: str) -> dict[str, object]:
        settings = get_settings()
        timeout = httpx.Timeout(settings.http_timeout_seconds)
        url = f"{settings.event_show_service_url.rstrip('/')}{path}"
        with httpx.Client(timeout=timeout, transport=self._transport) as client:
            resp = client.get(url, headers=self._headers())
        if resp.status_code == 404:
            raise DomainError(404, "SHOW_OR_VENUE_NOT_FOUND", "Requested show or venue not found.")
        if resp.status_code >= 500:
            raise UpstreamRetryableError(f"event-show-service returned {resp.status_code}")
        resp.raise_for_status()
        return dict(resp.json())

    def get_show(self, show_id: UUID) -> ShowDetails:
        try:
            data = catalog_circuit_breaker.call(self._get_json, f"/shows/{show_id}")
        except DomainError:
            raise
        except (pybreaker.CircuitBreakerError, httpx.HTTPError, UpstreamRetryableError) as exc:
            logger.warning("event_show_service_unavailable", error=type(exc).__name__)
            raise DomainError(
                503,
                "EVENT_SHOW_SERVICE_UNAVAILABLE",
                "Catalog service is temporarily unavailable. Please retry shortly.",
            ) from exc

        return ShowDetails(
            show_id=str(data["id"]),
            event_id=str(data["event_id"]),
            event_status=str(data["event_status"]),
            venue_id=str(data["venue_id"]),
            status=str(data["status"]),
            ticket_price=Decimal(str(data["ticket_price"])),
            currency=str(data["currency"]),
        )

    def get_venue_seats(self, venue_id: str) -> dict[str, VenueSeatInfo]:
        try:
            data = catalog_circuit_breaker.call(self._get_json, f"/venues/{venue_id}/seats")
        except DomainError:
            raise
        except (pybreaker.CircuitBreakerError, httpx.HTTPError, UpstreamRetryableError) as exc:
            logger.warning("event_show_service_unavailable", error=type(exc).__name__)
            raise DomainError(
                503,
                "EVENT_SHOW_SERVICE_UNAVAILABLE",
                "Catalog service is temporarily unavailable. Please retry shortly.",
            ) from exc

        seats_list = data.get("seats", [])
        result: dict[str, VenueSeatInfo] = {}
        if isinstance(seats_list, list):
            for item in seats_list:
                sid = str(item["id"])
                result[sid] = VenueSeatInfo(
                    seat_id=sid,
                    row=str(item["row"]),
                    seat_number=int(item["seat_number"]),
                    label=str(item.get("label", f"{item['row']}-{item['seat_number']}")),
                    category=str(item["category"]),
                )
        return result
