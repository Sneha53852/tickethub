## Summary
<!-- Describe the changes in this PR and link the story/epic IDs (e.g., ST-06, EPIC-03). -->

## Type of Change
- [ ] Feature / Story implementation
- [ ] Bug fix / Incident remediation
- [ ] Documentation / Contract update
- [ ] Infrastructure / CI / Observability

## Architectural & Contract Checklist
- [ ] Service boundaries respected (no cross-service database queries)
- [ ] DTOs / Serializers used (no ORM models exposed directly)
- [ ] Standard JSON error contract preserved (`timestamp`, `status`, `error_code`, `message`, `correlation_id`, `details`)
- [ ] `X-Correlation-Id` propagated and no secrets/JWTs logged
- [ ] AuthN/AuthZ rules enforced (`401`/`403`, owner checks, `ADMIN` checks)
- [ ] Migrations included (Django / Alembic) if schema changed

## Verification
- [ ] `ruff check` and `ruff format --check` pass
- [ ] `pytest` unit, concurrency, and integration tests pass
