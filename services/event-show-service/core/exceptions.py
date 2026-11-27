"""Central exception handling enforcing the TicketHub error JSON contract."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog
from rest_framework import status as http_status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

from core.logging import get_correlation_id

logger = structlog.get_logger(__name__)


class DomainError(Exception):
    """Controlled business/domain error mapped to uniform HTTP error contract."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        details: dict[str, Any] | list[Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details or {}


def build_error_payload(
    status_code: int,
    error_code: str,
    message: str,
    details: Any = None,
) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "status": status_code,
        "error_code": error_code,
        "message": message,
        "correlation_id": get_correlation_id(),
        "details": details if details is not None else {},
    }


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Uniform JSON error responses without exposing stack traces."""
    if isinstance(exc, DomainError):
        return Response(
            build_error_payload(exc.status_code, exc.error_code, exc.message, exc.details),
            status=exc.status_code,
        )

    response = exception_handler(exc, context)
    if response is not None:
        if isinstance(exc, NotAuthenticated | AuthenticationFailed):
            code = "UNAUTHENTICATED"
            status_code = http_status.HTTP_401_UNAUTHORIZED
            msg = str(exc.detail) if hasattr(exc, "detail") else "Authentication required."
            details: Any = {}
        elif isinstance(exc, PermissionDenied):
            code = "FORBIDDEN"
            status_code = http_status.HTTP_403_FORBIDDEN
            msg = "You do not have permission to perform this action."
            details = {}
        elif isinstance(exc, NotFound):
            code = "RESOURCE_NOT_FOUND"
            status_code = http_status.HTTP_404_NOT_FOUND
            msg = str(exc.detail) if hasattr(exc, "detail") else "Resource not found."
            details = {}
        elif isinstance(exc, ValidationError):
            code = "VALIDATION_ERROR"
            status_code = http_status.HTTP_400_BAD_REQUEST
            msg = "Request validation failed."
            details = response.data
        elif isinstance(exc, APIException):
            code = getattr(exc, "default_code", "API_ERROR").upper()
            status_code = response.status_code
            msg = str(exc.detail)
            details = response.data if isinstance(response.data, dict) else {}
        else:
            code = "REQUEST_ERROR"
            status_code = response.status_code
            msg = "Request failed."
            details = {}

        return Response(
            build_error_payload(status_code, code, msg, details),
            status=status_code,
        )

    logger.error("unhandled_exception", error_type=type(exc).__name__)
    return Response(
        build_error_payload(
            http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_SERVER_ERROR",
            "An unexpected internal error occurred.",
            {},
        ),
        status=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
