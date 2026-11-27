"""Prometheus metrics and /metrics endpoint for event-show-service."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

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
EVENTS_CREATED_TOTAL = Counter(
    "tickethub_events_created_total",
    "Total events created",
)
SHOWS_CREATED_TOTAL = Counter(
    "tickethub_shows_created_total",
    "Total shows created",
)


def metrics_view(request: HttpRequest) -> HttpResponse:
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
