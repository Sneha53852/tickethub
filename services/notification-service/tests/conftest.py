"""Pytest fixtures for notification-service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import Base, reset_engine
from app.main import create_app


def make_jwt(sub: str, roles: list[str] | None = None) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": sub,
        "realm_access": {"roles": roles or ["CUSTOMER"]},
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    return jwt.encode(payload, get_settings().jwt_test_secret, algorithm="HS256")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "notification_test.db"
    monkeypatch.setenv("NOTIFICATION_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("KAFKA_ENABLED", "false")
    engine = reset_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)

    app = create_app()
    with TestClient(app) as tc:
        yield tc
