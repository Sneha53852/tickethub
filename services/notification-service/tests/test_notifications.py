"""Tests for notification deduplication, log/SMTP senders, RBAC, and health/metrics."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.database import get_session_factory
from app.senders import LogNotificationSender, SmtpNotificationSender
from app.services import NotificationService
from tests.conftest import make_jwt


def test_event_deduplication_and_owner_access(client: TestClient) -> None:
    event_id = str(uuid.uuid4())
    booking_id = str(uuid.uuid4())
    payload = {
        "event_id": event_id,
        "event_type": "BookingConfirmed",
        "booking_id": booking_id,
        "customer_id": "cust-alice",
        "show_id": str(uuid.uuid4()),
        "seats": [{"seat_id": str(uuid.uuid4()), "seat_label": "A-1", "unit_price": "250.00"}],
        "total_amount": "250.00",
        "currency": "INR",
        "correlation_id": "corr-notif-1",
        "timestamp": datetime.now(UTC).isoformat(),
    }

    service = NotificationService(sender=LogNotificationSender())
    with get_session_factory()() as db:
        first = service.process_booking_confirmed(db, payload)
        assert first is not None
        assert first.status == "SENT"
        assert first.channel == "LOG"

        # Replay of same event_id -> deduplicated (no second notification created)
        replay = service.process_booking_confirmed(db, payload)
        assert replay is None

    # Unauthenticated -> 401
    assert client.get("/notifications").status_code == 401

    # Alice sees her 1 notification; Bob sees 0 and gets 403 on Alice's notification ID
    alice_headers = {"Authorization": f"Bearer {make_jwt('cust-alice')}"}
    bob_headers = {"Authorization": f"Bearer {make_jwt('cust-bob')}"}
    admin_headers = {"Authorization": f"Bearer {make_jwt('admin-1', ['ADMIN'])}"}

    alice_list = client.get("/notifications", headers=alice_headers)
    assert alice_list.status_code == 200
    assert len(alice_list.json()) == 1
    notif_id = alice_list.json()[0]["id"]

    assert client.get("/notifications", headers=bob_headers).json() == []
    assert client.get(f"/notifications/{notif_id}", headers=bob_headers).status_code == 403
    assert client.get(f"/notifications/{notif_id}", headers=admin_headers).status_code == 200


def test_smtp_sender_and_failure_isolation(client: TestClient) -> None:
    payload = {
        "event_id": str(uuid.uuid4()),
        "event_type": "BookingConfirmed",
        "booking_id": str(uuid.uuid4()),
        "customer_id": "cust-smtp",
        "show_id": str(uuid.uuid4()),
        "seats": [{"seat_id": str(uuid.uuid4()), "seat_label": "B-2", "unit_price": "300.00"}],
        "total_amount": "300.00",
        "currency": "INR",
        "correlation_id": "corr-smtp-1",
        "timestamp": datetime.now(UTC).isoformat(),
    }

    # Failing SMTP marks notification FAILED without crashing
    service = NotificationService(sender=SmtpNotificationSender())
    with (
        patch("app.senders.smtplib.SMTP", side_effect=OSError("SMTP unreachable")),
        get_session_factory()() as db,
    ):
        notif = service.process_booking_confirmed(db, payload)
        assert notif is not None
        assert notif.status == "FAILED"
        assert notif.channel == "EMAIL"
        assert "SMTP unreachable" in (notif.error_message or "")

    # Working SMTP marks notification SENT
    payload2 = {**payload, "event_id": str(uuid.uuid4())}
    smtp_mock = MagicMock()
    with patch("app.senders.smtplib.SMTP") as smtp_cls, get_session_factory()() as db:
        smtp_cls.return_value.__enter__.return_value = smtp_mock
        notif2 = service.process_booking_confirmed(db, payload2)
        assert notif2 is not None
        assert notif2.status == "SENT"
        smtp_mock.send_message.assert_called_once()

    assert client.get("/health").status_code == 200
    assert b"http_requests_total" in client.get("/metrics").content
    assert client.get("/docs").status_code == 200
