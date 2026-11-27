"""Tests for merging seat availability from booking-service and circuit breaker fallback."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import httpx
import pytest
from rest_framework.test import APIClient

from catalog.clients import BookingServiceClient, booking_circuit_breaker


@pytest.mark.django_db
def test_show_seats_merge_and_circuit_breaker_fallback(
    api_client: APIClient,
    admin_headers: dict[str, str],
) -> None:
    booking_circuit_breaker.close()

    ev = api_client.post("/events", {"title": "Dune 2"}, format="json", **admin_headers).json()
    api_client.post(f"/events/{ev['id']}/publish", **admin_headers)
    venue = api_client.post(
        "/venues", {"name": "Screen 1", "city": "Mumbai"}, format="json", **admin_headers
    ).json()
    seats = api_client.post(
        f"/venues/{venue['id']}/seats",
        {
            "seats": [
                {"row": "A", "seat_number": 1, "category": "REGULAR"},
                {"row": "A", "seat_number": 2, "category": "REGULAR"},
                {"row": "A", "seat_number": 3, "category": "VIP"},
            ]
        },
        format="json",
        **admin_headers,
    ).json()["seats"]

    start = datetime.now(UTC) + timedelta(days=1)
    show = api_client.post(
        "/shows",
        {
            "event_id": ev["id"],
            "venue_id": venue["id"],
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=3)).isoformat(),
            "ticket_price": "250.00",
            "currency": "INR",
        },
        format="json",
        **admin_headers,
    ).json()

    seat1, seat2, seat3 = seats[0]["id"], seats[1]["id"], seats[2]["id"]

    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"seat_states": {seat1: "RESERVED", seat2: "BOOKED"}},
        )

    client = BookingServiceClient(transport=httpx.MockTransport(ok_handler))
    with patch("catalog.services.BookingServiceClient", return_value=client):
        resp = api_client.get(f"/shows/{show['id']}/seats")
    assert resp.status_code == 200
    body = resp.json()
    assert body["degraded"] is False
    by_id = {s["seat_id"]: s["status"] for s in body["seats"]}
    assert by_id == {seat1: "RESERVED", seat2: "BOOKED", seat3: "AVAILABLE"}

    # Simulate repeated upstream failures -> circuit opens and falls back gracefully
    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "down"})

    failing_client = BookingServiceClient(transport=httpx.MockTransport(fail_handler))
    with patch("catalog.services.BookingServiceClient", return_value=failing_client):
        for _ in range(4):
            fallback_resp = api_client.get(f"/shows/{show['id']}/seats")
            assert fallback_resp.status_code == 200
            assert fallback_resp.json()["degraded"] is True
            assert all(s["status"] == "UNKNOWN" for s in fallback_resp.json()["seats"])

    booking_circuit_breaker.close()
