"""Tests for payment initiation, authoritative booking amount, failure, and ownership."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import FakeBookingClient, make_jwt


def test_simulated_payment_success_failure_and_authoritative_amount(
    client: TestClient,
    fake_booking_client: FakeBookingClient,
) -> None:
    b_ok = fake_booking_client.seed_booking(
        customer_id="cust-alice", total_amount=Decimal("750.00")
    )
    b_fail = fake_booking_client.seed_booking(
        customer_id="cust-alice", total_amount=Decimal("300.00")
    )
    alice_headers = {"Authorization": f"Bearer {make_jwt('cust-alice')}"}
    bob_headers = {"Authorization": f"Bearer {make_jwt('cust-bob')}"}

    # Unauthenticated -> 401
    assert client.post("/payments", json={"booking_id": b_ok}).status_code == 401

    # Client-supplied amount is rejected (never trusted, ST-46)
    tamper = client.post(
        "/payments",
        json={"booking_id": b_ok, "amount": "1.00"},
        headers=alice_headers,
    )
    assert tamper.status_code == 422

    # Bob cannot pay for Alice's booking -> 403
    assert (
        client.post("/payments", json={"booking_id": b_ok}, headers=bob_headers).status_code == 403
    )

    # Alice pays successfully -> amount comes from booking (750.00)
    ok_resp = client.post(
        "/payments",
        json={"booking_id": b_ok, "simulate_outcome": "SUCCESS"},
        headers={**alice_headers, "X-Correlation-Id": "corr-pay-1"},
    )
    assert ok_resp.status_code == 201
    assert ok_resp.headers["X-Correlation-Id"] == "corr-pay-1"
    p_ok = ok_resp.json()
    assert p_ok["status"] == "SUCCESS"
    assert Decimal(p_ok["amount"]) == Decimal("750.00")
    assert b_ok in fake_booking_client.confirmed_calls

    # Duplicate payment for already-paid booking rejected
    dup = client.post("/payments", json={"booking_id": b_ok}, headers=alice_headers)
    assert dup.status_code == 409

    # Bob cannot inspect Alice's payment -> 403
    assert client.get(f"/payments/{p_ok['id']}", headers=bob_headers).status_code == 403
    assert client.get(f"/payments/{p_ok['id']}", headers=alice_headers).status_code == 200

    # Simulated failure notifies booking-service fail-payment
    fail_resp = client.post(
        "/payments",
        json={"booking_id": b_fail, "simulate_outcome": "FAILED"},
        headers=alice_headers,
    )
    assert fail_resp.status_code == 201
    assert fail_resp.json()["status"] == "FAILED"
    assert b_fail in fake_booking_client.failed_calls
