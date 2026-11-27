# TicketHub

Production-grade event and movie ticket booking platform built with Python `3.12+` using a strict microservices architecture (Phase 1: Sprints `S0`–`S13` / `EPIC-00`–`EPIC-13`).

## Architecture Overview

- **`services/event-show-service` (`:8001`):** Django + DRF + Django ORM + `drf-spectacular` + `boto3` S3 poster storage. Owns `Event`, `Venue`, `Seat`, and `Show`.
- **`services/booking-service` (`:8002`):** FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic. Owns `Booking`, `BookingSeat`, and `IdempotencyRecord`, seat locking (`SELECT ... FOR UPDATE` + partial unique index), TTL expiry worker, immutable pricing snapshots, and Kafka `booking.confirmed` publisher.
- **`services/payment-service` (`:8003`):** FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic. Owns `Payment` and `WebhookEvent`, pluggable `PaymentProvider` (`SimulatedPaymentProvider` and `RazorpaySandboxProvider`), and HMAC-verified idempotent webhook handling.
- **`services/notification-service` (`:8004`):** FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic + Kafka consumer worker (`confluent-kafka`). Owns `Notification` and `ProcessedEvent`, event deduplication, development log sender, and SMTP email delivery.
- **Infrastructure (`infra/`):**
  - Single PostgreSQL instance initialized with 4 isolated databases (`tickethub_event_show`, `tickethub_booking`, `tickethub_payment`, `tickethub_notification`)
  - NGINX API Gateway (`X-Correlation-Id` injection & propagation)
  - Keycloak (`tickethub` realm, `CUSTOMER` & `ADMIN` roles)
  - Apache Kafka (`booking.confirmed` multi-partition topic)
  - MinIO (S3-compatible object storage for event posters)
  - Prometheus, Grafana, and Jaeger (metrics & OpenTelemetry tracing)

## Quick Start

```bash
cp .env.example .env
docker compose up --build
```

## Documentation
- [Domain Boundaries](docs/contracts/domain-boundaries.md)
- [API Contracts](docs/contracts/api-contracts.md)
- [Kafka Events](docs/contracts/events.md)
- [Operations & Release Runbook](docs/handovers/runbook.md)
- [Incident Template](docs/incidents/incident-template.md)
