# TicketHub API Contracts (`ST-02`, `ST-46`)

## 1. Standard Error Contract (`ST-50`, `ST-51`)
Every service uses a central exception handler that never leaks stack traces and returns:

```json
{
  "timestamp": "2026-11-27T04:09:17.123456Z",
  "status": 409,
  "error_code": "SEAT_ALREADY_RESERVED",
  "message": "One or more selected seats are already reserved or booked.",
  "correlation_id": "2c8d8a5e-6a2f-4e6f-a35b-3b879a8d1001",
  "details": {
    "seat_ids": ["11111111-1111-1111-1111-111111111111"]
  }
}
```

## 2. Pricing Snapshot Rule (`ST-46`)
1. `Show` in `event-show-service` owns `ticket_price` and `currency`.
2. On `POST /bookings`, `booking-service` fetches the authoritative `ticket_price` and `currency` from `event-show-service` and stores `total_amount = ticket_price * seat_count` on `Booking` as an immutable snapshot.
3. Subsequent updates to `Show.ticket_price` never mutate existing `Booking.total_amount` values.
4. On `POST /payments`, `payment-service` fetches `total_amount` and `currency` from `booking-service` (`/internal/bookings/{id}`) and **never** trusts any amount supplied by the client.

## 3. Authentication & Gateway Prefix
- Client traffic enters via NGINX API Gateway (`/api/...`), which strips `/api` and injects/propagates `X-Correlation-Id`.
- Protected endpoints require `Authorization: Bearer <JWT>` (`401 UNAUTHENTICATED` when missing/invalid).
- Admin endpoints require role `ADMIN` (`403 FORBIDDEN` otherwise).
- Customer ID is always extracted from the verified JWT `sub` claim.

## 4. Service Endpoints Summary

### `event-show-service` (`:8001`, OpenAPI `/api/docs/`)
- `GET /health`, `GET /metrics`
- `GET /events` (public, paginated, `PUBLISHED` only), `GET /events/{id}`
- `POST /events` (`ADMIN`), `PATCH /events/{id}` (`ADMIN`)
- `POST /events/{id}/publish` (`ADMIN`), `POST /events/{id}/cancel` (`ADMIN`)
- `POST /events/{id}/poster` (`ADMIN`, multipart `file`), `GET /events/{id}/poster`
- `GET /venues`, `POST /venues` (`ADMIN`), `GET /venues/{id}`
- `GET /venues/{id}/seats`, `POST /venues/{id}/seats` (`ADMIN`)
- `GET /shows` (public, paginated), `GET /shows/{id}`
- `POST /shows` (`ADMIN`), `PATCH /shows/{id}` (`ADMIN`)
- `POST /shows/{id}/transition` (`ADMIN`, body `{"target_status": "OPEN" | "SOLD_OUT" | "CANCELLED" | "COMPLETED"}`)
- `GET /shows/{show_id}/seats` (public, merges venue seats with `booking-service` reservation states)

### `booking-service` (`:8002`, OpenAPI `/docs`)
- `GET /health`, `GET /metrics`
- `POST /bookings` (`CUSTOMER`/`ADMIN`, requires `Idempotency-Key` header, body `{"show_id": "...", "seat_ids": ["..."]}`)
- `GET /bookings/{booking_id}` (owner or `ADMIN`)
- `POST /bookings/{booking_id}/cancel` (owner or `ADMIN`, `PENDING_PAYMENT` only)
- Internal routes (`X-Internal-Token`):
  - `GET /internal/shows/{show_id}/seat-states`
  - `GET /internal/bookings/{booking_id}`
  - `POST /internal/bookings/{booking_id}/confirm`
  - `POST /internal/bookings/{booking_id}/fail-payment`

### `payment-service` (`:8003`, OpenAPI `/docs`)
- `GET /health`, `GET /metrics`
- `POST /payments` (`CUSTOMER`/`ADMIN`, body `{"booking_id": "...", "simulate_outcome": "SUCCESS" | "FAILED" | null}`)
- `GET /payments/{payment_id}` (owner or `ADMIN`)
- `POST /payments/webhook` (HMAC verified via `x-razorpay-signature`, deduplicated via `x-razorpay-event-id`)

### `notification-service` (`:8004`, OpenAPI `/docs`)
- `GET /health`, `GET /metrics`
- `GET /notifications` (`CUSTOMER` sees own; `ADMIN` sees all or filters by `booking_id`)
- `GET /notifications/{notification_id}` (owner or `ADMIN`)
