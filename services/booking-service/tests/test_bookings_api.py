"""Tests for booking creation, pricing snapshot, idempotency, cancellation, and auth."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import FakeCatalogClient, make_jwt


def test_booking_snapshot_idempotency_cancel_and_auth(
    client: TestClient,
    fake_catalog: FakeCatalogClient,
) -> None:
    show_id = str(uuid.uuid4())
    seat_1, seat_2 = fake_catalog.seat_ids[0], fake_catalog.seat_ids[1]
    alice_token = make_jwt("cust-alice")
    bob_token = make_jwt("cust-bob")
    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    # Unauthenticated -> 401
    unauth = client.post("/bookings", json={"show_id": show_id, "seat_ids": [seat_1]})
    assert unauth.status_code == 401
    assert unauth.json()["error_code"] == "UNAUTHENTICATED"

    # Missing Idempotency-Key -> 400
    missing_idem = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_1]},
        headers=alice_headers,
    )
    assert missing_idem.status_code == 400
    assert missing_idem.json()["error_code"] == "MISSING_IDEMPOTENCY_KEY"

    # Create booking with 2 seats at 250.00 -> total_amount = 500.00
    resp1 = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_1, seat_2]},
        headers={**alice_headers, "Idempotency-Key": "idem-1", "X-Correlation-Id": "corr-b1"},
    )
    assert resp1.status_code == 201
    assert resp1.headers["X-Correlation-Id"] == "corr-b1"
    b1 = resp1.json()
    assert b1["status"] == "PENDING_PAYMENT"
    assert Decimal(b1["total_amount"]) == Decimal("500.00")
    assert b1["customer_id"] == "cust-alice"

    # Retry with same Idempotency-Key returns exact original booking without duplicating
    resp_retry = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_1, seat_2]},
        headers={**alice_headers, "Idempotency-Key": "idem-1"},
    )
    assert resp_retry.status_code == 201
    assert resp_retry.json()["id"] == b1["id"]

    # Reuse same Idempotency-Key with different payload -> 409
    resp_conflict = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_1]},
        headers={**alice_headers, "Idempotency-Key": "idem-1"},
    )
    assert resp_conflict.status_code == 409
    assert resp_conflict.json()["error_code"] == "IDEMPOTENCY_KEY_CONFLICT"

    # Mutate show price later -> existing booking snapshot stays 500.00 (ST-46)
    fake_catalog.ticket_price = Decimal("999.00")
    get_b1 = client.get(f"/bookings/{b1['id']}", headers=alice_headers)
    assert get_b1.status_code == 200
    assert Decimal(get_b1.json()["total_amount"]) == Decimal("500.00")

    # Different customer cannot read or cancel Alice's booking -> 403
    assert client.get(f"/bookings/{b1['id']}", headers=bob_headers).status_code == 403
    assert client.post(f"/bookings/{b1['id']}/cancel", headers=bob_headers).status_code == 403

    # Alice cancels PENDING_PAYMENT booking -> seats released
    cancel_resp = client.post(f"/bookings/{b1['id']}/cancel", headers=alice_headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    # Seat can now be booked again
    resp2 = client.post(
        "/bookings",
        json={"show_id": show_id, "seat_ids": [seat_1]},
        headers={**bob_headers, "Idempotency-Key": "idem-bob-1"},
    )
    assert resp2.status_code == 201
    assert Decimal(resp2.json()["total_amount"]) == Decimal("999.00")
