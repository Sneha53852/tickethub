"""Observability middleware for correlation IDs, tracing, and Prometheus metrics."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable

import structlog
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from opentelemetry import trace

from core.logging import configure_logging, set_correlation_id
from core.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL
from core.telemetry import configure_telemetry

configure_telemetry()
configure_logging()
logger = structlog.get_logger(__name__)
tracer = trace.get_tracer(__name__)


class ObservabilityMiddleware:
    """Propagates X-Correlation-Id, creates OTel spans, and records metrics."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        correlation_id = request.META.get("HTTP_X_CORRELATION_ID") or str(uuid.uuid4())
        set_correlation_id(correlation_id)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

        start = time.perf_counter()
        with tracer.start_as_current_span(f"{request.method} {request.path}") as span:
            span.set_attribute("http.method", request.method or "")
            span.set_attribute("http.target", request.path)
            span.set_attribute("tickethub.correlation_id", correlation_id)
            response = self.get_response(request)
            span.set_attribute("http.status_code", response.status_code)

        elapsed = time.perf_counter() - start
        if request.path != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(
                service=settings.SERVICE_NAME,
                method=request.method,
                path=request.path,
                status=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                service=settings.SERVICE_NAME,
                method=request.method,
                path=request.path,
            ).observe(elapsed)
            logger.info(
                "http_request_completed",
                method=request.method,
                path=request.path,
                status_code=response.status_code,
                duration_ms=round(elapsed * 1000, 2),
            )

        response["X-Correlation-Id"] = correlation_id
        return response
