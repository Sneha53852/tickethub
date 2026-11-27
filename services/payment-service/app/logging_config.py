"""Structured JSON logging with secret redaction for payment-service."""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from typing import Any

import structlog
from opentelemetry import trace

from app.config import get_settings

_correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")

SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "password",
        "secret",
        "token",
        "jwt",
        "signature",
        "x-internal-token",
    }
)


def set_correlation_id(correlation_id: str) -> None:
    _correlation_id_var.set(correlation_id)


def get_correlation_id() -> str:
    return _correlation_id_var.get()


def _redact_secrets(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    for key in list(event_dict.keys()):
        if any(s in key.lower() for s in SENSITIVE_KEYS):
            event_dict[key] = "[REDACTED]"
    return event_dict


def _inject_context(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    event_dict.setdefault("service", get_settings().service_name)
    event_dict.setdefault("correlation_id", get_correlation_id())
    event_dict.setdefault("booking_id", None)
    event_dict.setdefault("payment_id", None)

    span = trace.get_current_span()
    span_ctx = span.get_span_context() if span else None
    trace_id = (
        format(span_ctx.trace_id, "032x")
        if span_ctx and span_ctx.is_valid
        else "00000000000000000000000000000000"
    )
    event_dict.setdefault("trace_id", trace_id)
    return event_dict


def configure_logging() -> None:
    level = getattr(logging, get_settings().log_level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _inject_context,
            _redact_secrets,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
