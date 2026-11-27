"""Configuration settings for booking-service."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    service_name: str = "booking-service"
    database_url: str = os.getenv("BOOKING_DATABASE_URL", "sqlite:///./booking.db")
    event_show_service_url: str = os.getenv(
        "EVENT_SHOW_SERVICE_URL", "http://event-show-service:8001"
    )
    internal_service_token: str = os.getenv("INTERNAL_SERVICE_TOKEN", "dev-internal-service-token")
    http_timeout_seconds: float = float(os.getenv("HTTP_TIMEOUT_SECONDS", "3.0"))

    auth_mode: str = os.getenv("AUTH_MODE", "test")
    keycloak_issuer: str = os.getenv("KEYCLOAK_ISSUER", "http://keycloak:8080/realms/tickethub")
    keycloak_jwks_url: str = os.getenv(
        "KEYCLOAK_JWKS_URL",
        "http://keycloak:8080/realms/tickethub/protocol/openid-connect/certs",
    )
    keycloak_audience: str = os.getenv("KEYCLOAK_AUDIENCE", "tickethub-api")
    jwt_test_secret: str = os.getenv("JWT_TEST_SECRET", "tickethub-ci-test-secret-key-32bytes!")

    booking_ttl_seconds: int = int(os.getenv("BOOKING_TTL_SECONDS", "600"))
    expiry_poll_interval_seconds: int = int(os.getenv("EXPIRY_POLL_INTERVAL_SECONDS", "15"))

    kafka_enabled: bool = os.getenv("KAFKA_ENABLED", "false").lower() == "true"
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_booking_confirmed_topic: str = os.getenv(
        "KAFKA_BOOKING_CONFIRMED_TOPIC", "booking.confirmed"
    )

    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    otel_enabled: bool = os.getenv("OTEL_ENABLED", "false").lower() == "true"
    otel_exporter_otlp_endpoint: str = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "")


def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("BOOKING_DATABASE_URL", "sqlite:///./booking.db"),
        event_show_service_url=os.getenv(
            "EVENT_SHOW_SERVICE_URL", "http://event-show-service:8001"
        ),
        internal_service_token=os.getenv("INTERNAL_SERVICE_TOKEN", "dev-internal-service-token"),
        http_timeout_seconds=float(os.getenv("HTTP_TIMEOUT_SECONDS", "3.0")),
        auth_mode=os.getenv("AUTH_MODE", "test"),
        keycloak_issuer=os.getenv("KEYCLOAK_ISSUER", "http://keycloak:8080/realms/tickethub"),
        keycloak_jwks_url=os.getenv(
            "KEYCLOAK_JWKS_URL",
            "http://keycloak:8080/realms/tickethub/protocol/openid-connect/certs",
        ),
        keycloak_audience=os.getenv("KEYCLOAK_AUDIENCE", "tickethub-api"),
        jwt_test_secret=os.getenv("JWT_TEST_SECRET", "tickethub-ci-test-secret-key-32bytes!"),
        booking_ttl_seconds=int(os.getenv("BOOKING_TTL_SECONDS", "600")),
        expiry_poll_interval_seconds=int(os.getenv("EXPIRY_POLL_INTERVAL_SECONDS", "15")),
        kafka_enabled=os.getenv("KAFKA_ENABLED", "false").lower() == "true",
        kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
        kafka_booking_confirmed_topic=os.getenv(
            "KAFKA_BOOKING_CONFIRMED_TOPIC", "booking.confirmed"
        ),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        otel_enabled=os.getenv("OTEL_ENABLED", "false").lower() == "true",
        otel_exporter_otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", ""),
    )
