# Incident Postmortem Template (`ST-29`)

## Incident Metadata
- **Incident ID:** `INC-YYYY-NNN`
- **Date / Time (UTC):** `YYYY-MM-DD HH:MM UTC`
- **Severity:** `SEV-1 | SEV-2 | SEV-3`
- **Affected Service(s):** `event-show-service | booking-service | payment-service | notification-service | gateway`
- **Correlation ID(s) / Trace ID(s):** `<uuid>`

---

## 1. Symptom
Describe what users or automated monitors observed (HTTP status codes, error codes from standard error JSON, latency spikes, queue lag).

## 2. Diagnosis
Detail the investigation steps taken:
- Logs queried via `structlog` fields (`correlation_id`, `booking_id`, `payment_id`, `trace_id`)
- Prometheus / Grafana metrics inspected
- Jaeger distributed traces reviewed
- Database locks / Kafka consumer lag checked

## 3. Root Cause
Explain the exact technical or operational cause of the failure.

## 4. Fix (Immediate Remediation)
Document the actions taken to restore normal service (config change, hotfix, circuit breaker reset, rollback).

## 5. Prevention (Follow-up Action Items)
| Action Item | Owner | Target Date | Ticket / Story |
|---|---|---|---|
| Add regression test for failure mode | | | |
| Update alert threshold or runbook | | | |
