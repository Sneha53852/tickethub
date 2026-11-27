"""Tests for TTL expiry worker, late payment rejection, and Kafka event publishing."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import get_session_factory
from app.kafka_producer import InMemoryEventPublisher
from app.services import expire_overdue_bookings
from tests.conftest import FakeCatalogClient, make_jwt


def test_expiry_releases_seats_and_blocks_confirmation(
    client: TestClient,
    fake_catalog: FakeCatalogClient,
) -> None:
    show_id = str(uuid.uuid4())
    seat_id = fake_catalog.seat_ids[0]
    token = make_jwt("cust-exp")
    internal_headers = {"X-Internal-Token": get_settings().internal_service_token}

    created = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_id]},
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "exp-1"},
    ).json()
    booking_id = created["id"]

    # Run expiry worker with future timestamp past expires_at
    with get_session_factory()() as db:
        expired_count = expire_overdue_bookings(db, now=datetime.now(UTC) + timedelta(minutes=30))
    assert expired_count == 1

    # Booking status is EXPIRED and late confirmation is blocked
    fetched = client.get(f"/bookings/{booking_id}", headers={"Authorization": f"Bearer {token}"})
    assert fetched.json()["status"] == "EXPIRED"

    late_confirm = client.post(
        f"/internal/bookings/{booking_id}/confirm",
        headers=internal_headers,
    )
    assert late_confirm.status_code == 409

    # Seat is available again for a new booking
    rebook = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_id]},
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "exp-2"},
    )
    assert rebook.status_code == 201


def test_confirm_publishes_booking_confirmed_event_and_blocks_cancel(
    client: TestClient,
    fake_catalog: FakeCatalogClient,
    memory_publisher: InMemoryEventPublisher,
) -> None:
    show_id = str(uuid.uuid4())
    seat_id = fake_catalog.seat_ids[1]
    token = make_jwt("cust-conf")
    internal_headers = {"X-Internal-Token": get_settings().internal_service_token}

    created = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_id]},
        headers={
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": "conf-1",
            "X-Correlation-Id": "corr-conf",
        },
    ).json()
    booking_id = created["id"]

    confirm_resp = client.post(
        f"/internal/bookings/{booking_id}/confirm",
        headers={**internal_headers, "X-Correlation-Id": "corr-conf"},
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["status"] == "CONFIRMED"

    # Kafka BookingConfirmed event published with schema fields (ST-19)
    assert len(memory_publisher.events) == 1
    evt = memory_publisher.events[0]
    assert evt["event_type"] == "BookingConfirmed"
    assert evt["booking_id"] == booking_id
    assert evt["customer_id"] == "cust-conf"
    assert evt["show_id"] == show_id
    assert evt["currency"] == "INR"
    assert len(evt["seats"]) == 1

    # Confirmed booking cannot be cancelled in Phase 1 (ST-52)
    cancel_resp = client.post(
        f"/bookings/{booking_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert cancel_resp.status_code == 409
    assert cancel_resp.json()["error_code"] == "CANNOT_CANCEL_CONFIRMED_BOOKING"
