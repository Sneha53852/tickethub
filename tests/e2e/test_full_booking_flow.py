"""E2E test suite verifying the full cross-service TicketHub booking flow (ST-62)."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import jwt
import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
JWT_SECRET = "tickethub-e2e-test-secret-32-bytes!"
INTERNAL_TOKEN = "tickethub-e2e-internal-token"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_healthy(url: str, timeout: float = 25.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(url, timeout=1.0)
            if resp.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Service did not become healthy in time: {url}")


def _make_jwt(sub: str, roles: list[str]) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sub,
            "realm_access": {"roles": roles},
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        JWT_SECRET,
        algorithm="HS256",
    )


def _gateway_call(
    urls: dict[str, str],
    method: str,
    api_path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, object] | None = None,
) -> httpx.Response:
    """Routes /api/... requests just like NGINX gateway while propagating X-Correlation-Id."""
    req_headers = dict(headers or {})
    req_headers.setdefault("X-Correlation-Id", f"gw-{uuid.uuid4().hex[:10]}")
    if api_path.startswith(("/api/events", "/api/shows", "/api/venues")):
        base = urls["event_show"]
    elif api_path.startswith("/api/bookings"):
        base = urls["booking"]
    elif api_path.startswith("/api/payments"):
        base = urls["payment"]
    elif api_path.startswith("/api/notifications"):
        base = urls["notification"]
    else:
        raise ValueError(f"Unknown route: {api_path}")
    target = base + api_path.removeprefix("/api")
    return httpx.request(method, target, headers=req_headers, json=json_body, timeout=10.0)


@pytest.fixture(scope="module")
def live_services(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    work_dir = tmp_path_factory.mktemp("e2e")
    sink_file = work_dir / "kafka_booking_confirmed.jsonl"

    ports = {
        "event_show": _free_port(),
        "booking": _free_port(),
        "payment": _free_port(),
        "notification": _free_port(),
    }
    urls = {k: f"http://127.0.0.1:{p}" for k, p in ports.items()}

    base_env = os.environ.copy()
    base_env.update(
        {
            "AUTH_MODE": "test",
            "JWT_TEST_SECRET": JWT_SECRET,
            "INTERNAL_SERVICE_TOKEN": INTERNAL_TOKEN,
            "EVENT_SHOW_SERVICE_URL": urls["event_show"],
            "BOOKING_SERVICE_URL": urls["booking"],
            "PAYMENT_SERVICE_URL": urls["payment"],
            "NOTIFICATION_SERVICE_URL": urls["notification"],
            "KAFKA_ENABLED": "false",
            "S3_ENABLED": "false",
            "OTEL_ENABLED": "false",
        }
    )

    es_dir = ROOT_DIR / "services" / "event-show-service"
    bk_dir = ROOT_DIR / "services" / "booking-service"
    py_dir = ROOT_DIR / "services" / "payment-service"
    nt_dir = ROOT_DIR / "services" / "notification-service"

    es_env = {**base_env, "EVENT_SHOW_DATABASE_URL": f"sqlite:///{work_dir / 'es.db'}"}
    bk_env = {
        **base_env,
        "BOOKING_DATABASE_URL": f"sqlite:///{work_dir / 'bk.db'}",
        "LOCAL_EVENT_SINK_FILE": str(sink_file),
    }
    py_env = {
        **base_env,
        "PAYMENT_DATABASE_URL": f"sqlite:///{work_dir / 'py.db'}",
        "PAYMENT_PROVIDER": "simulated",
    }
    nt_env = {**base_env, "NOTIFICATION_DATABASE_URL": f"sqlite:///{work_dir / 'nt.db'}"}

    # Run real migrations for all 4 isolated databases
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"], cwd=es_dir, env=es_env, check=True
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=bk_dir, env=bk_env, check=True
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=py_dir, env=py_env, check=True
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=nt_dir, env=nt_env, check=True
    )

    procs = [
        subprocess.Popen(
            [
                sys.executable,
                "manage.py",
                "runserver",
                f"127.0.0.1:{ports['event_show']}",
                "--noreload",
            ],
            cwd=es_dir,
            env=es_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(ports["booking"]),
            ],
            cwd=bk_dir,
            env=bk_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(ports["payment"]),
            ],
            cwd=py_dir,
            env=py_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(ports["notification"]),
            ],
            cwd=nt_dir,
            env=nt_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
    ]

    try:
        for url in urls.values():
            _wait_healthy(f"{url}/health")
        yield {
            "urls": urls,
            "sink_file": sink_file,
            "nt_db": work_dir / "nt.db",
            "nt_dir": nt_dir,
        }
    finally:
        for p in procs:
            p.terminate()
            p.wait(timeout=5)


def test_full_end_to_end_booking_payment_and_notification(
    live_services: dict[str, object],
) -> None:
    urls: dict[str, str] = live_services["urls"]  # type: ignore[assignment]
    sink_file: Path = live_services["sink_file"]  # type: ignore[assignment]
    nt_db: Path = live_services["nt_db"]  # type: ignore[assignment]
    nt_dir: Path = live_services["nt_dir"]  # type: ignore[assignment]

    admin_headers = {"Authorization": f"Bearer {_make_jwt('admin-e2e', ['ADMIN', 'CUSTOMER'])}"}
    cust_headers = {"Authorization": f"Bearer {_make_jwt('cust-e2e', ['CUSTOMER'])}"}

    # 1. Admin creates Event -> Publishes -> Creates Venue + Seats -> Creates Show -> Opens Show
    ev = _gateway_call(
        urls,
        "POST",
        "/api/events",
        headers=admin_headers,
        json_body={"title": "Interstellar IMAX", "category": "MOVIE", "duration_minutes": 169},
    )
    assert ev.status_code == 201
    event_id = ev.json()["id"]

    assert (
        _gateway_call(
            urls, "POST", f"/api/events/{event_id}/publish", headers=admin_headers
        ).status_code
        == 200
    )

    venue = _gateway_call(
        urls,
        "POST",
        "/api/venues",
        headers=admin_headers,
        json_body={"name": "IMAX Screen", "city": "Hyderabad"},
    )
    assert venue.status_code == 201
    venue_id = venue.json()["id"]

    seats = _gateway_call(
        urls,
        "POST",
        f"/api/venues/{venue_id}/seats",
        headers=admin_headers,
        json_body={
            "seats": [
                {"row": "A", "seat_number": 1, "category": "VIP"},
                {"row": "A", "seat_number": 2, "category": "VIP"},
            ]
        },
    )
    assert seats.status_code == 201
    seat_1 = seats.json()["seats"][0]["id"]
    seat_2 = seats.json()["seats"][1]["id"]

    start = datetime.now(UTC) + timedelta(days=2)
    show = _gateway_call(
        urls,
        "POST",
        "/api/shows",
        headers=admin_headers,
        json_body={
            "event_id": event_id,
            "venue_id": venue_id,
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=3)).isoformat(),
            "ticket_price": "400.00",
            "currency": "INR",
        },
    )
    assert show.status_code == 201
    show_id = show.json()["id"]

    assert (
        _gateway_call(
            urls,
            "POST",
            f"/api/shows/{show_id}/transition",
            headers=admin_headers,
            json_body={"target_status": "OPEN"},
        ).status_code
        == 200
    )

    # 2. Browse public catalog & seat availability
    assert _gateway_call(urls, "GET", "/api/events").json()["count"] == 1
    avail = _gateway_call(urls, "GET", f"/api/shows/{show_id}/seats")
    assert avail.status_code == 200
    assert all(s["status"] == "AVAILABLE" for s in avail.json()["seats"])

    # 3. Concurrent reservation test on seat_2 across 4 users -> single winner
    def race_seat_2(idx: int) -> int:
        headers = {
            "Authorization": f"Bearer {_make_jwt(f'racer-{idx}', ['CUSTOMER'])}",
            "Idempotency-Key": f"e2e-race-{idx}",
        }
        r = _gateway_call(
            urls,
            "POST",
            "/api/bookings",
            headers=headers,
            json_body={"show_id": show_id, "seat_ids": [seat_2]},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        race_results = list(pool.map(race_seat_2, range(4)))
    assert race_results.count(201) == 1
    assert race_results.count(409) == 3

    # 4. Customer reserves seat_1 with correlation ID
    corr_id = "e2e-flow-corr-001"
    booking_resp = _gateway_call(
        urls,
        "POST",
        "/api/bookings",
        headers={**cust_headers, "Idempotency-Key": "e2e-book-1", "X-Correlation-Id": corr_id},
        json_body={"show_id": show_id, "seat_ids": [seat_1]},
    )
    assert booking_resp.status_code == 201
    assert booking_resp.headers["X-Correlation-Id"] == corr_id
    booking_id = booking_resp.json()["id"]
    assert Decimal(booking_resp.json()["total_amount"]) == Decimal("400.00")

    # 5. Show price changes after booking -> snapshot stays 400.00
    assert (
        _gateway_call(
            urls,
            "PATCH",
            f"/api/shows/{show_id}",
            headers=admin_headers,
            json_body={"ticket_price": "900.00"},
        ).status_code
        == 200
    )

    # 6. Payment service charges authoritative 400.00 and confirms booking
    pay_resp = _gateway_call(
        urls,
        "POST",
        "/api/payments",
        headers={**cust_headers, "X-Correlation-Id": corr_id},
        json_body={"booking_id": booking_id, "simulate_outcome": "SUCCESS"},
    )
    assert pay_resp.status_code == 201
    assert pay_resp.json()["status"] == "SUCCESS"
    assert Decimal(pay_resp.json()["amount"]) == Decimal("400.00")

    # 7. Booking is CONFIRMED and seat_1 is BOOKED in event-show-service
    assert (
        _gateway_call(urls, "GET", f"/api/bookings/{booking_id}", headers=cust_headers).json()[
            "status"
        ]
        == "CONFIRMED"
    )
    seat_map = {
        s["seat_id"]: s["status"]
        for s in _gateway_call(urls, "GET", f"/api/shows/{show_id}/seats").json()["seats"]
    }
    assert seat_map[seat_1] == "BOOKED"
    assert seat_map[seat_2] == "RESERVED"

    # 8. BookingConfirmed event was emitted and notification-service processes & deduplicates it
    lines = sink_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    confirmed_event = json.loads(lines[0])
    assert confirmed_event["booking_id"] == booking_id

    consume_script = (
        "import json; "
        "from app.database import reset_engine, get_session_factory; "
        "from app.services import NotificationService; "
        f"reset_engine('sqlite:///{nt_db.as_posix()}'); "
        f"evt = json.loads({lines[0]!r}); "
        "svc = NotificationService(); "
        "db = get_session_factory()(); "
        "svc.process_booking_confirmed(db, evt); "
        "svc.process_booking_confirmed(db, evt); "
        "db.close()"
    )
    subprocess.run([sys.executable, "-c", consume_script], cwd=nt_dir, check=True)

    # 9. Customer queries notification-service and sees exactly 1 SENT notification
    notifs = _gateway_call(urls, "GET", "/api/notifications", headers=cust_headers)
    assert notifs.status_code == 200
    items = notifs.json()
    assert len(items) == 1
    assert items[0]["booking_id"] == booking_id
    assert items[0]["status"] == "SENT"
