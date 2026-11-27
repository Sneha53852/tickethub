"""Tests for Event, Venue, Seat, Show CRUD, transitions, RBAC, and public browsing."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_event_venue_show_lifecycle_and_rbac(
    api_client: APIClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
) -> None:
    # Unauthenticated admin mutation -> 401
    resp = api_client.post("/events", {"title": "Inception"}, format="json")
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "UNAUTHENTICATED"

    # Customer admin mutation -> 403
    resp = api_client.post("/events", {"title": "Inception"}, format="json", **customer_headers)
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "FORBIDDEN"

    # Admin creates event (starts in DRAFT)
    resp = api_client.post(
        "/events",
        {"title": "Inception IMAX", "category": "MOVIE", "duration_minutes": 148},
        format="json",
        **admin_headers,
    )
    assert resp.status_code == 201
    event_id = resp.json()["id"]
    assert resp.json()["status"] == "DRAFT"

    # Public GET /events returns PUBLISHED only
    public_list = api_client.get("/events")
    assert public_list.status_code == 200
    assert public_list.json()["count"] == 0

    # Invalid transition DRAFT -> CANCELLED rejected (ST-48)
    bad_cancel = api_client.post(f"/events/{event_id}/cancel", **admin_headers)
    assert bad_cancel.status_code == 422
    assert bad_cancel.json()["error_code"] == "INVALID_STATE_TRANSITION"

    # Valid transition DRAFT -> PUBLISHED
    pub_resp = api_client.post(f"/events/{event_id}/publish", **admin_headers)
    assert pub_resp.status_code == 200
    assert pub_resp.json()["status"] == "PUBLISHED"

    # Public GET /events now includes it
    public_list = api_client.get("/events")
    assert public_list.json()["count"] == 1
    assert public_list.json()["results"][0]["id"] == event_id

    # Unknown event -> 404
    unknown = api_client.get(f"/events/{uuid.uuid4()}")
    assert unknown.status_code == 404
    assert unknown.json()["error_code"] == "EVENT_NOT_FOUND"

    # Venue & seats
    v_resp = api_client.post(
        "/venues",
        {"name": "Grand Cinema", "city": "Bengaluru", "address": "MG Road"},
        format="json",
        **admin_headers,
    )
    assert v_resp.status_code == 201
    venue_id = v_resp.json()["id"]

    s_resp = api_client.post(
        f"/venues/{venue_id}/seats",
        {
            "seats": [
                {"row": "A", "seat_number": 1, "category": "VIP"},
                {"row": "A", "seat_number": 2, "category": "REGULAR"},
            ]
        },
        format="json",
        **admin_headers,
    )
    assert s_resp.status_code == 201
    assert len(s_resp.json()["seats"]) == 2

    # Show validation: end_time <= start_time rejected
    start = datetime.now(UTC) + timedelta(days=1)
    bad_show = api_client.post(
        "/shows",
        {
            "event_id": event_id,
            "venue_id": venue_id,
            "start_time": start.isoformat(),
            "end_time": start.isoformat(),
            "ticket_price": "350.00",
            "currency": "INR",
        },
        format="json",
        **admin_headers,
    )
    assert bad_show.status_code == 400

    # Valid show creation (starts SCHEDULED)
    show_resp = api_client.post(
        "/shows",
        {
            "event_id": event_id,
            "venue_id": venue_id,
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=2)).isoformat(),
            "ticket_price": "350.00",
            "currency": "INR",
        },
        format="json",
        **admin_headers,
    )
    assert show_resp.status_code == 201
    show_id = show_resp.json()["id"]
    assert show_resp.json()["status"] == "SCHEDULED"

    # Invalid show transition SCHEDULED -> SOLD_OUT rejected
    bad_trans = api_client.post(
        f"/shows/{show_id}/transition",
        {"target_status": "SOLD_OUT"},
        format="json",
        **admin_headers,
    )
    assert bad_trans.status_code == 422

    # Valid transition SCHEDULED -> OPEN -> COMPLETED
    open_trans = api_client.post(
        f"/shows/{show_id}/transition",
        {"target_status": "OPEN"},
        format="json",
        **admin_headers,
    )
    assert open_trans.status_code == 200
    assert open_trans.json()["status"] == "OPEN"

    comp_trans = api_client.post(
        f"/shows/{show_id}/transition",
        {"target_status": "COMPLETED"},
        format="json",
        **admin_headers,
    )
    assert comp_trans.status_code == 200
    assert comp_trans.json()["status"] == "COMPLETED"
