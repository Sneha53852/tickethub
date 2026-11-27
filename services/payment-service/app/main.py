"""FastAPI application entrypoint for payment-service."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Callable

import structlog
from fastapi import FastAPI, Request, Response
from opentelemetry import trace

from app.exceptions import register_exception_handlers
from app.logging_config import configure_logging, set_correlation_id
from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL
from app.routers import router
from app.telemetry import configure_telemetry

configure_telemetry()
configure_logging()
tracer = trace.get_tracer(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title="TicketHub Payment Service API",
        description="Manages payment lifecycle, pluggable providers, and verified webhooks.",
        version="1.0.0",
    )
    register_exception_handlers(app)

    @app.middleware("http")
    async def observability_middleware(
        request: Request, call_next: Callable[[Request], AsyncIterator[Response]]
    ) -> Response:
        correlation_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())
        set_correlation_id(correlation_id)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

        start = time.perf_counter()
        with tracer.start_as_current_span(f"{request.method} {request.url.path}") as span:
            span.set_attribute("http.method", request.method)
            span.set_attribute("http.target", request.url.path)
            span.set_attribute("tickethub.correlation_id", correlation_id)
            response = await call_next(request)
            span.set_attribute("http.status_code", response.status_code)

        elapsed = time.perf_counter() - start
        if request.url.path != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(
                service="payment-service",
                method=request.method,
                path=request.url.path,
                status=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                service="payment-service",
                method=request.method,
                path=request.url.path,
            ).observe(elapsed)

        response.headers["X-Correlation-Id"] = correlation_id
        return response

    app.include_router(router)
    return app


app = create_app()
