"""Multi-threaded concurrency test proving only one winner can reserve a seat (ST-07)."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from tests.conftest import FakeCatalogClient, make_jwt


def test_concurrent_seat_reservation_single_winner(
    client: TestClient,
    fake_catalog: FakeCatalogClient,
) -> None:
    show_id = str(uuid.uuid4())
    contested_seat = fake_catalog.seat_ids[0]
    workers = 6

    def attempt_reserve(idx: int) -> int:
        token = make_jwt(f"cust-{idx}")
        resp = client.post(
            "/bookings",
            json={"show_id": show_id, "seat_ids": [contested_seat]},
            headers={
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": f"concurrent-key-{idx}",
            },
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=workers) as pool:
        statuses = list(pool.map(attempt_reserve, range(workers)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == workers - 1
