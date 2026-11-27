"""Pytest fixtures for event-show-service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from django.conf import settings
from rest_framework.test import APIClient


def make_jwt(sub: str, roles: list[str]) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": sub,
        "realm_access": {"roles": roles},
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_TEST_SECRET, algorithm="HS256")


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def admin_headers() -> dict[str, str]:
    token = make_jwt("admin-user-1", ["ADMIN", "CUSTOMER"])
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@pytest.fixture
def customer_headers() -> dict[str, str]:
    token = make_jwt("cust-user-1", ["CUSTOMER"])
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}
