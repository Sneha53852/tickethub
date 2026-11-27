"""Prometheus metrics for notification-service."""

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
NOTIFICATIONS_TOTAL = Counter(
    "tickethub_notifications_total",
    "Total notifications processed by status",
    ["status", "channel"],
)
