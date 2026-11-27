"""Pytest fixtures for booking-service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.clients import ShowDetails, VenueSeatInfo
from app.config import get_settings
from app.database import Base, reset_engine
from app.kafka_producer import InMemoryEventPublisher
from app.main import create_app
from app.routers import get_booking_service
from app.services import BookingService


class FakeCatalogClient:
    def __init__(
        self,
        *,
        ticket_price: Decimal = Decimal("250.00"),
        show_status: str = "OPEN",
        event_status: str = "PUBLISHED",
    ) -> None:
        self.ticket_price = ticket_price
        self.show_status = show_status
        self.event_status = event_status
        self.venue_id = str(uuid.uuid4())
        self.seat_ids = [str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())]

    def get_show(self, show_id: uuid.UUID) -> ShowDetails:
        return ShowDetails(
            show_id=str(show_id),
            event_id=str(uuid.uuid4()),
            event_status=self.event_status,
            venue_id=self.venue_id,
            status=self.show_status,
            ticket_price=self.ticket_price,
            currency="INR",
        )

    def get_venue_seats(self, venue_id: str) -> dict[str, VenueSeatInfo]:
        return {
            sid: VenueSeatInfo(
                seat_id=sid,
                row="A",
                seat_number=idx + 1,
                label=f"A-{idx + 1}",
                category="REGULAR",
            )
            for idx, sid in enumerate(self.seat_ids)
        }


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
def fake_catalog() -> FakeCatalogClient:
    return FakeCatalogClient()


@pytest.fixture
def memory_publisher() -> InMemoryEventPublisher:
    return InMemoryEventPublisher()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_catalog: FakeCatalogClient,
    memory_publisher: InMemoryEventPublisher,
) -> TestClient:
    db_file = tmp_path / "booking_test.db"
    monkeypatch.setenv("BOOKING_DATABASE_URL", f"sqlite:///{db_file}")
    engine = reset_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)

    app = create_app()
    app.dependency_overrides[get_booking_service] = lambda: BookingService(
        catalog_client=fake_catalog,
        event_publisher=memory_publisher,
    )
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
