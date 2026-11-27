"""Tests for Razorpay sandbox provider, HMAC webhook verification, and replay idempotency."""

from __future__ import annotations

import hashlib
import hmac
import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import Base, reset_engine
from app.main import create_app
from app.providers import RazorpaySandboxProvider
from app.routers import get_payment_service
from app.services import PaymentService
from tests.conftest import FakeBookingClient, make_jwt


def _sign_payload(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_razorpay_order_and_verified_idempotent_webhook(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "razorpay_test.db"
    monkeypatch.setenv("PAYMENT_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "test-rzp-webhook-secret")
    engine = reset_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)

    fake_booking = FakeBookingClient()
    booking_id = fake_booking.seed_booking(customer_id="cust-rzp", total_amount=Decimal("400.00"))

    def rzp_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/orders")
        return httpx.Response(200, json={"id": "order_rzp_12345", "status": "created"})

    rzp_provider = RazorpaySandboxProvider(transport=httpx.MockTransport(rzp_handler))
    app = create_app()
    app.dependency_overrides[get_payment_service] = lambda: PaymentService(
        booking_client=fake_booking,
        provider=rzp_provider,
    )

    with TestClient(app) as client:
        alice_headers = {"Authorization": f"Bearer {make_jwt('cust-rzp')}"}
        init_resp = client.post(
            "/payments",
            json={"booking_id": booking_id},
            headers=alice_headers,
        )
        assert init_resp.status_code == 201
        payment = init_resp.json()
        assert payment["status"] == "PENDING"
        assert payment["provider_order_id"] == "order_rzp_12345"

        webhook_body = json.dumps(
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_rzp_999",
                            "order_id": "order_rzp_12345",
                        }
                    }
                },
            }
        ).encode("utf-8")

        # Invalid signature -> 401
        bad_sig = client.post(
            "/payments/webhook",
            content=webhook_body,
            headers={
                "x-razorpay-signature": "invalid-sig",
                "x-razorpay-event-id": "evt-rzp-1",
            },
        )
        assert bad_sig.status_code == 401
        assert bad_sig.json()["error_code"] == "INVALID_WEBHOOK_SIGNATURE"

        # Valid HMAC signature -> processed and booking confirmed
        sig = _sign_payload(webhook_body, get_settings().razorpay_webhook_secret)
        ok_hook = client.post(
            "/payments/webhook",
            content=webhook_body,
            headers={
                "x-razorpay-signature": sig,
                "x-razorpay-event-id": "evt-rzp-1",
            },
        )
        assert ok_hook.status_code == 200
        assert ok_hook.json()["status"] == "processed"
        assert booking_id in fake_booking.confirmed_calls

        # Replay of same event_id -> duplicate_ignored, confirm_booking not called twice
        replay_hook = client.post(
            "/payments/webhook",
            content=webhook_body,
            headers={
                "x-razorpay-signature": sig,
                "x-razorpay-event-id": "evt-rzp-1",
            },
        )
        assert replay_hook.status_code == 200
        assert replay_hook.json()["status"] == "duplicate_ignored"
        assert len(fake_booking.confirmed_calls) == 1

        # Health & metrics check
        assert client.get("/health").status_code == 200
        assert b"http_requests_total" in client.get("/metrics").content
        assert client.get("/docs").status_code == 200
