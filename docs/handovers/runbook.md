# TicketHub Operations & Release Runbook (`ST-45`, `ST-33`)

## 1. Prerequisites
- Docker & Docker Compose v2
- Python 3.12+ (for local development and running test suites outside containers)

## 2. Local Containerized Startup (`ST-61`)
1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Start the entire stack (PostgreSQL with 4 databases, Kafka, Keycloak, MinIO, Prometheus, Grafana, Jaeger, Gateway, and all 4 services):
   ```bash
   docker compose up --build -d
   ```
3. Verify health checks:
   ```bash
   curl -f http://localhost:8080/api/events/health || curl -f http://localhost:8001/health
   curl -f http://localhost:8002/health
   curl -f http://localhost:8003/health
   curl -f http://localhost:8004/health
   ```
4. Endpoints:
   - API Gateway: `http://localhost:8080`
   - `event-show-service` OpenAPI: `http://localhost:8001/api/docs/`
   - `booking-service` OpenAPI: `http://localhost:8002/docs`
   - `payment-service` OpenAPI: `http://localhost:8003/docs`
   - `notification-service` OpenAPI: `http://localhost:8004/docs`
   - Keycloak Admin Console: `http://localhost:8085`
   - Prometheus: `http://localhost:9090`
   - Grafana: `http://localhost:3000`
   - Jaeger UI: `http://localhost:16686`

## 3. Database Migrations
- `event-show-service`: `python manage.py migrate`
- `booking-service`: `alembic upgrade head`
- `payment-service`: `alembic upgrade head`
- `notification-service`: `alembic upgrade head`

Each service Dockerfile runs its migrations on container startup before launching the HTTP server.

## 4. Local Lint & Test Verification
Run per service:
```bash
cd services/event-show-service && ruff check . && pytest -v
cd services/booking-service && ruff check . && pytest -v
cd services/payment-service && ruff check . && pytest -v
cd services/notification-service && ruff check . && pytest -v
```
Run end-to-end tests:
```bash
pytest tests/e2e -v
```

## 5. Release & Rollback Procedure (`ST-33`)
### Release Steps
1. Verify CI green (`lint-and-test-services` and `e2e-tests`) on target commit.
2. Tag release (`git tag -a v1.0.0 -m "Phase 1 Release"`).
3. Run additive database migrations first (`alembic upgrade head` / `python manage.py migrate`).
4. Roll out services sequentially (`event-show-service` -> `booking-service` -> `payment-service` -> `notification-service` -> `gateway`), verifying `/health` and `/metrics` after each step.

### Rollback Steps
1. Identify impacted service(s) via Grafana error-rate panels, Prometheus alerts, and Jaeger traces.
2. Re-deploy the previous known-good container image tag via `docker compose up -d --no-deps <service>`.
3. Only downgrade schema migrations (`alembic downgrade -1` or `manage.py migrate <app> <prev>`) if a schema change is non-backward-compatible; never drop data columns during an emergency rollback.
4. Replay any unprocessed Kafka events on `booking.confirmed` if `notification-service` lagged during rollback.
