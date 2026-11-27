"""Configuration settings for payment-service."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    service_name: str = "payment-service"
    database_url: str = os.getenv("PAYMENT_DATABASE_URL", "sqlite:///./payment.db")
    booking_service_url: str = os.getenv("BOOKING_SERVICE_URL", "http://booking-service:8002")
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

    payment_provider: str = os.getenv("PAYMENT_PROVIDER", "simulated")
    simulated_default_outcome: str = os.getenv("SIMULATED_DEFAULT_OUTCOME", "SUCCESS")
    razorpay_key_id: str = os.getenv("RAZORPAY_KEY_ID", "rzp_test_placeholder")
    razorpay_key_secret: str = os.getenv("RAZORPAY_KEY_SECRET", "dev-razorpay-secret")
    razorpay_webhook_secret: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "dev-webhook-secret")
    razorpay_api_base_url: str = os.getenv("RAZORPAY_API_BASE_URL", "https://api.razorpay.com/v1")

    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    otel_enabled: bool = os.getenv("OTEL_ENABLED", "false").lower() == "true"
    otel_exporter_otlp_endpoint: str = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "")


def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("PAYMENT_DATABASE_URL", "sqlite:///./payment.db"),
        booking_service_url=os.getenv("BOOKING_SERVICE_URL", "http://booking-service:8002"),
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
        payment_provider=os.getenv("PAYMENT_PROVIDER", "simulated"),
        simulated_default_outcome=os.getenv("SIMULATED_DEFAULT_OUTCOME", "SUCCESS"),
        razorpay_key_id=os.getenv("RAZORPAY_KEY_ID", "rzp_test_placeholder"),
        razorpay_key_secret=os.getenv("RAZORPAY_KEY_SECRET", "dev-razorpay-secret"),
        razorpay_webhook_secret=os.getenv("RAZORPAY_WEBHOOK_SECRET", "dev-webhook-secret"),
        razorpay_api_base_url=os.getenv("RAZORPAY_API_BASE_URL", "https://api.razorpay.com/v1"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        otel_enabled=os.getenv("OTEL_ENABLED", "false").lower() == "true",
        otel_exporter_otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", ""),
    )
