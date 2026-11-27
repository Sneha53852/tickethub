# TicketHub Kafka Event Contracts (`ST-19`)

## Topic: `booking.confirmed`
- **Partitions:** `3` (configured in `docker-compose.yml` / Kafka auto-create or topic init)
- **Producer:** `booking-service` (published when a `PENDING_PAYMENT` booking transitions to `CONFIRMED`)
- **Consumer Group:** `notification-service-group` (`notification-service`)
- **Partition Key:** `booking_id` (ensures ordering per booking)

### Schema: `BookingConfirmed` (v1)

```json
{
  "event_id": "7d1a9c20-3f9b-4f88-9d2a-8c0e11223344",
  "event_type": "BookingConfirmed",
  "booking_id": "9f6e8d7c-1234-4abc-9def-001122334455",
  "customer_id": "cust-alice-001",
  "show_id": "11223344-5566-7788-99aa-bbccddeeff00",
  "seats": [
    {
      "seat_id": "aaaa1111-2222-3333-4444-555566667777",
      "seat_label": "A-1",
      "unit_price": "250.00"
    }
  ],
  "total_amount": "250.00",
  "currency": "INR",
  "correlation_id": "req-abc-123",
  "timestamp": "2026-11-27T04:10:00.000000Z"
}
```

### Delivery & Idempotency Guarantees (`ST-20`, `ST-58`)
1. `notification-service` commits Kafka offsets only after persisting `ProcessedEvent` and dispatching/recording `Notification`.
2. If `notification-service` is down when bookings confirm, messages remain retained on `booking.confirmed` and are processed upon restart.
3. Replayed messages with an already-recorded `event_id` in `processed_events` are acknowledged and ignored without creating duplicate notifications.
4. Notification delivery failures (`SMTP` errors) mark the `Notification` record as `FAILED` and never roll back or alter `Booking` state.
