# TicketHub Domain Boundaries & Entity Ownership (`ST-01`)

## 1. Service Isolation & Database Ownership
TicketHub uses a single PostgreSQL server in Docker Compose hosting **four strictly isolated databases**. Services never read from or write to another service's database; all cross-service interactions occur via versioned REST APIs (`httpx`) or Apache Kafka events (`confluent-kafka`).

| Service | Port | Tech Stack | Database | Owned Entities |
|---|---|---|---|---|
| `event-show-service` | `8001` | Django + DRF + Django ORM | `tickethub_event_show` | `Event`, `Venue`, `Seat`, `Show` |
| `booking-service` | `8002` | FastAPI + SQLAlchemy 2.x + Alembic | `tickethub_booking` | `Booking`, `BookingSeat`, `IdempotencyRecord` |
| `payment-service` | `8003` | FastAPI + SQLAlchemy 2.x + Alembic | `tickethub_payment` | `Payment`, `WebhookEvent` |
| `notification-service` | `8004` | FastAPI + SQLAlchemy 2.x + Alembic + Kafka Consumer | `tickethub_notification` | `Notification`, `ProcessedEvent` |

> **Architectural Rule:** There is no separate inventory service. Seat layouts belong to `Venue` (`event-show-service`), while live reservation/booking state (`RESERVED`, `BOOKED`) belongs to `booking-service` (`BookingSeat`) and is merged dynamically on `GET /shows/{showId}/seats`.

---

## 2. Entity Status Models & Valid Transitions (`ST-48`)

### Event (`event-show-service`)
- `DRAFT` -> `PUBLISHED` -> `CANCELLED`
- Invalid transitions (e.g., `DRAFT -> CANCELLED`, `CANCELLED -> PUBLISHED`, `PUBLISHED -> DRAFT`) are rejected with `422 Unprocessable Entity` (`INVALID_STATE_TRANSITION`).

### Show (`event-show-service`)
- `SCHEDULED` -> `OPEN` -> `SOLD_OUT | CANCELLED | COMPLETED`
- Terminal states: `SOLD_OUT`, `CANCELLED`, `COMPLETED`.

### Booking (`booking-service`)
- `PENDING_PAYMENT` -> `CONFIRMED` | `EXPIRED` | `CANCELLED` | `PAYMENT_FAILED`
- `CONFIRMED` bookings cannot be cancelled in Phase 1 (`409 CANNOT_CANCEL_CONFIRMED_BOOKING`).

### BookingSeat (`booking-service`)
- `RESERVED` (active hold with partial unique index on `(show_id, seat_id)`)
- `BOOKED` (confirmed seat with partial unique index on `(show_id, seat_id)`)
- `RELEASED` (freed on `EXPIRED`, `CANCELLED`, or `PAYMENT_FAILED`)

### Payment (`payment-service`)
- `INITIATED` -> `PENDING` -> `SUCCESS` | `FAILED`

### Notification (`notification-service`)
- `PENDING` -> `SENT` | `FAILED`

---

## 3. System Capabilities / Scenarios Mapping (`SC-01` .. `SC-16`)

| ID | Capability / Scenario | Primary Services | Verification |
|---|---|---|---|
| `SC-01` | Service health & OpenAPI discovery (`/health`, `/docs`, `/api/docs/`) | All 4 services | Service health & OpenAPI tests |
| `SC-02` | Admin event, venue, seat layout, and show creation | `event-show-service` | Admin CRUD & RBAC tests |
| `SC-03` | Controlled Event & Show lifecycle transitions | `event-show-service` | State machine tests |
| `SC-04` | Public browsing of `PUBLISHED` events, shows, and merged seat availability | `event-show-service` + `booking-service` | Availability merge tests |
| `SC-05` | Immutable ticket pricing snapshot on booking creation | `event-show-service` + `booking-service` + `payment-service` | Price change snapshot test |
| `SC-06` | Single-winner concurrent seat reservation (`SELECT ... FOR UPDATE` + partial unique index) | `booking-service` | Multi-threaded concurrency test |
| `SC-07` | TTL reservation expiry & automatic seat release | `booking-service` | Expiry worker tests |
| `SC-08` | Idempotent `POST /bookings` via `Idempotency-Key` | `booking-service` | Retry idempotency tests |
| `SC-09` | Customer booking cancellation before payment | `booking-service` | Cancel & reject-confirmed tests |
| `SC-10` | Simulated & Razorpay sandbox payment initiation & authoritative amount lookup | `payment-service` + `booking-service` | Payment provider tests |
| `SC-11` | Verified Razorpay webhook signature (`x-razorpay-signature`) & event deduplication | `payment-service` | HMAC & replay tests |
| `SC-12` | Event-driven `BookingConfirmed` Kafka publish & consumer-group delivery | `booking-service` + `notification-service` | Kafka pub/sub & deduplication tests |
| `SC-13` | API Gateway routing & `X-Correlation-Id` propagation | `gateway` + all services | Header propagation tests |
| `SC-14` | Keycloak Bearer JWT validation (`401`/`403`) & resource ownership checks | All services | AuthN/AuthZ tests |
| `SC-15` | Bounded timeouts, `tenacity` GET-only retries & `pybreaker` circuit breakers | `event-show-service` + `booking-service` + `payment-service` | Resilience & circuit-open tests |
| `SC-16` | Structured JSON logging, `/metrics`, OpenTelemetry tracing & S3 poster uploads | All services | Observability & S3 tests |
