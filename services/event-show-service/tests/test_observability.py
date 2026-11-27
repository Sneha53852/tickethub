"""Tests for /health, /metrics, OpenAPI docs, correlation ID, and error contract."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_metrics_openapi_and_correlation_id(api_client: APIClient) -> None:
    health = api_client.get("/health", HTTP_X_CORRELATION_ID="corr-es-123")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "event-show-service"}
    assert health["X-Correlation-Id"] == "corr-es-123"

    metrics = api_client.get("/metrics")
    assert metrics.status_code == 200
    assert b"http_requests_total" in metrics.content

    schema = api_client.get("/api/schema/")
    assert schema.status_code == 200

    docs = api_client.get("/api/docs/")
    assert docs.status_code == 200

    # Verify uniform error contract contains required keys and no stack traces
    err = api_client.get(
        "/events/00000000-0000-0000-0000-000000000000", HTTP_X_CORRELATION_ID="c-1"
    )
    assert err.status_code == 404
    body = err.json()
    assert set(body.keys()) == {
        "timestamp",
        "status",
        "error_code",
        "message",
        "correlation_id",
        "details",
    }
    assert body["correlation_id"] == "c-1"
