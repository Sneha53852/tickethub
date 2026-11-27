"""Configuration settings for notification-service."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    service_name: str = "notification-service"
    database_url: str = os.getenv("NOTIFICATION_DATABASE_URL", "sqlite:///./notification.db")

    auth_mode: str = os.getenv("AUTH_MODE", "test")
    keycloak_issuer: str = os.getenv("KEYCLOAK_ISSUER", "http://keycloak:8080/realms/tickethub")
    keycloak_jwks_url: str = os.getenv(
        "KEYCLOAK_JWKS_URL",
        "http://keycloak:8080/realms/tickethub/protocol/openid-connect/certs",
    )
    keycloak_audience: str = os.getenv("KEYCLOAK_AUDIENCE", "tickethub-api")
    jwt_test_secret: str = os.getenv("JWT_TEST_SECRET", "tickethub-ci-test-secret-key-32bytes!")

    kafka_enabled: bool = os.getenv("KAFKA_ENABLED", "false").lower() == "true"
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_booking_confirmed_topic: str = os.getenv(
        "KAFKA_BOOKING_CONFIRMED_TOPIC", "booking.confirmed"
    )
    kafka_group_id: str = os.getenv("KAFKA_NOTIFICATION_GROUP_ID", "notification-service-group")

    notification_sender: str = os.getenv("NOTIFICATION_SENDER", "log")
    smtp_host: str = os.getenv("SMTP_HOST", "localhost")
    smtp_port: int = int(os.getenv("SMTP_PORT", "1025"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_use_tls: bool = os.getenv("SMTP_USE_TLS", "false").lower() == "true"
    smtp_from_email: str = os.getenv("SMTP_FROM_EMAIL", "noreply@tickethub.local")

    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    otel_enabled: bool = os.getenv("OTEL_ENABLED", "false").lower() == "true"
    otel_exporter_otlp_endpoint: str = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "")


def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("NOTIFICATION_DATABASE_URL", "sqlite:///./notification.db"),
        auth_mode=os.getenv("AUTH_MODE", "test"),
        keycloak_issuer=os.getenv("KEYCLOAK_ISSUER", "http://keycloak:8080/realms/tickethub"),
        keycloak_jwks_url=os.getenv(
            "KEYCLOAK_JWKS_URL",
            "http://keycloak:8080/realms/tickethub/protocol/openid-connect/certs",
        ),
        keycloak_audience=os.getenv("KEYCLOAK_AUDIENCE", "tickethub-api"),
        jwt_test_secret=os.getenv("JWT_TEST_SECRET", "tickethub-ci-test-secret-key-32bytes!"),
        kafka_enabled=os.getenv("KAFKA_ENABLED", "false").lower() == "true",
        kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
        kafka_booking_confirmed_topic=os.getenv(
            "KAFKA_BOOKING_CONFIRMED_TOPIC", "booking.confirmed"
        ),
        kafka_group_id=os.getenv("KAFKA_NOTIFICATION_GROUP_ID", "notification-service-group"),
        notification_sender=os.getenv("NOTIFICATION_SENDER", "log"),
        smtp_host=os.getenv("SMTP_HOST", "localhost"),
        smtp_port=int(os.getenv("SMTP_PORT", "1025")),
        smtp_username=os.getenv("SMTP_USERNAME", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_use_tls=os.getenv("SMTP_USE_TLS", "false").lower() == "true",
        smtp_from_email=os.getenv("SMTP_FROM_EMAIL", "noreply@tickethub.local"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        otel_enabled=os.getenv("OTEL_ENABLED", "false").lower() == "true",
        otel_exporter_otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", ""),
    )
