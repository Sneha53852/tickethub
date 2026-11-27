"""Kafka consumer worker for booking.confirmed events (ST-19, ST-20)."""

from __future__ import annotations

import json
import threading
from typing import Any

import structlog

from app.config import get_settings
from app.database import get_session_factory
from app.services import NotificationService

logger = structlog.get_logger(__name__)


class KafkaConsumerWorker:
    """Runs a confluent-kafka Consumer in a background thread with manual offset commits."""

    def __init__(self, service: NotificationService | None = None) -> None:
        self.service = service or NotificationService()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="kafka-consumer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def _run(self) -> None:
        from confluent_kafka import Consumer

        settings = get_settings()
        consumer = Consumer(
            {
                "bootstrap.servers": settings.kafka_bootstrap_servers,
                "group.id": settings.kafka_group_id,
                "auto.offset.reset": "earliest",
                "enable.auto.commit": False,
            }
        )
        consumer.subscribe([settings.kafka_booking_confirmed_topic])
        logger.info(
            "kafka_consumer_started",
            topic=settings.kafka_booking_confirmed_topic,
            group_id=settings.kafka_group_id,
        )
        try:
            while not self._stop_event.is_set():
                msg = consumer.poll(timeout=1.0)
                if msg is None:
                    continue
                if msg.error():
                    logger.warning("kafka_consumer_poll_error", error=str(msg.error()))
                    continue
                try:
                    payload: dict[str, Any] = json.loads(msg.value().decode("utf-8"))
                    with get_session_factory()() as db:
                        self.service.process_booking_confirmed(db, payload)
                    consumer.commit(message=msg, asynchronous=False)
                except Exception as exc:
                    logger.error("kafka_message_processing_failed", error=type(exc).__name__)
        finally:
            consumer.close()
