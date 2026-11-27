"""Pytest fixtures for payment-service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.clients import BookingSnapshot
from app.config import get_settings
from app.database import Base, reset_engine
from app.exceptions import DomainError
from app.main import create_app
from app.providers import SimulatedPaymentProvider
from app.routers import get_payment_service
from app.services import PaymentService


class FakeBookingClient:
    def __init__(self) -> None:
        self.bookings: dict[str, BookingSnapshot] = {}
        self.confirmed_calls: list[str] = []
        self.failed_calls: list[str] = []

    def seed_booking(
        self,
        *,
        booking_id: str | None = None,
        customer_id: str = "cust-alice",
        status: str = "PENDING_PAYMENT",
        total_amount: Decimal = Decimal("500.00"),
    ) -> str:
        bid = booking_id or str(uuid.uuid4())
        self.bookings[bid] = BookingSnapshot(
            booking_id=bid,
            customer_id=customer_id,
            status=status,
            total_amount=total_amount,
            currency="INR",
        )
        return bid

    def get_booking(self, booking_id: str) -> BookingSnapshot:
        if booking_id not in self.bookings:
            raise DomainError(404, "BOOKING_NOT_FOUND", "Booking not found.")
        return self.bookings[booking_id]

    def confirm_booking(self, booking_id: str) -> None:
        snap = self.bookings[booking_id]
        if snap.status == "EXPIRED":
            raise DomainError(409, "BOOKING_EXPIRED", "Booking expired.")
        self.bookings[booking_id] = BookingSnapshot(
            booking_id=snap.booking_id,
            customer_id=snap.customer_id,
            status="CONFIRMED",
            total_amount=snap.total_amount,
            currency=snap.currency,
        )
        self.confirmed_calls.append(booking_id)

    def fail_payment_booking(self, booking_id: str) -> None:
        snap = self.bookings[booking_id]
        self.bookings[booking_id] = BookingSnapshot(
            booking_id=snap.booking_id,
            customer_id=snap.customer_id,
            status="PAYMENT_FAILED",
            total_amount=snap.total_amount,
            currency=snap.currency,
        )
        self.failed_calls.append(booking_id)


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
def fake_booking_client() -> FakeBookingClient:
    return FakeBookingClient()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_booking_client: FakeBookingClient,
) -> TestClient:
    db_file = tmp_path / "payment_test.db"
    monkeypatch.setenv("PAYMENT_DATABASE_URL", f"sqlite:///{db_file}")
    engine = reset_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)

    app = create_app()
    app.dependency_overrides[get_payment_service] = lambda: PaymentService(
        booking_client=fake_booking_client,
        provider=SimulatedPaymentProvider(),
    )
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
