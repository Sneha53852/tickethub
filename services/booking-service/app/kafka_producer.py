"""Kafka event producer for BookingConfirmed events (ST-19, ST-60)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Protocol

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)


class EventPublisher(Protocol):
    def publish_booking_confirmed(self, payload: dict[str, Any]) -> None: ...


class KafkaEventPublisher:
    """Publishes BookingConfirmed events to Apache Kafka using confluent-kafka."""

    def __init__(self, bootstrap_servers: str | None = None, topic: str | None = None) -> None:
        settings = get_settings()
        self.bootstrap_servers = bootstrap_servers or settings.kafka_bootstrap_servers
        self.topic = topic or settings.kafka_booking_confirmed_topic
        self._producer: Any = None

    def _get_producer(self) -> Any:
        if self._producer is None:
            from confluent_kafka import Producer

            self._producer = Producer({"bootstrap.servers": self.bootstrap_servers})
        return self._producer

    def publish_booking_confirmed(self, payload: dict[str, Any]) -> None:
        producer = self._get_producer()
        key = str(payload["booking_id"]).encode("utf-8")
        value = json.dumps(payload).encode("utf-8")
        producer.produce(self.topic, key=key, value=value)
        producer.flush(timeout=5.0)
        logger.info(
            "kafka_event_published",
            topic=self.topic,
            event_id=payload.get("event_id"),
            booking_id=payload.get("booking_id"),
        )


class InMemoryEventPublisher:
    """In-memory event publisher for automated tests when Kafka is disabled."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def publish_booking_confirmed(self, payload: dict[str, Any]) -> None:
        self.events.append(payload)
        sink_path = os.getenv("LOCAL_EVENT_SINK_FILE", "").strip()
        if sink_path:
            path = Path(sink_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload) + "\n")
        logger.info(
            "in_memory_event_published",
            event_id=payload.get("event_id"),
            booking_id=payload.get("booking_id"),
        )


_default_memory_publisher = InMemoryEventPublisher()


def get_event_publisher() -> EventPublisher:
    settings = get_settings()
    if settings.kafka_enabled:
        return KafkaEventPublisher()
    return _default_memory_publisher
