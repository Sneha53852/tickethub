"""Prometheus metrics for booking-service."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["service", "method", "path", "status"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["service", "method", "path"],
)
BOOKINGS_CREATED_TOTAL = Counter(
    "tickethub_bookings_created_total",
    "Total bookings created",
)
BOOKINGS_CONFIRMED_TOTAL = Counter(
    "tickethub_bookings_confirmed_total",
    "Total bookings confirmed",
)
BOOKINGS_EXPIRED_TOTAL = Counter(
    "tickethub_bookings_expired_total",
    "Total bookings expired",
)
