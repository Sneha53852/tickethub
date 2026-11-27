"""Notification delivery senders: development log sender and SMTP email provider (ST-21)."""

from __future__ import annotations

import smtplib
import uuid
from email.message import EmailMessage
from typing import Protocol

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)


class NotificationSender(Protocol):
    channel: str

    def send(self, *, recipient: str, subject: str, body: str, booking_id: str) -> str: ...


class LogNotificationSender:
    """Development sender logging structured JSON confirmation messages."""

    channel = "LOG"

    def send(self, *, recipient: str, subject: str, body: str, booking_id: str) -> str:
        ref = f"log-{uuid.uuid4().hex[:12]}"
        logger.info(
            "notification_dispatched_log",
            booking_id=booking_id,
            recipient=recipient,
            subject=subject,
            provider_reference=ref,
        )
        return ref


class SmtpNotificationSender:
    """Configurable SMTP email sender."""

    channel = "EMAIL"

    def send(self, *, recipient: str, subject: str, body: str, booking_id: str) -> str:
        settings = get_settings()
        msg = EmailMessage()
        msg["From"] = settings.smtp_from_email
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)

        ref = f"smtp-{uuid.uuid4().hex[:12]}"
        logger.info(
            "notification_dispatched_smtp",
            booking_id=booking_id,
            recipient=recipient,
            provider_reference=ref,
        )
        return ref


def get_notification_sender() -> NotificationSender:
    if get_settings().notification_sender.lower() == "smtp":
        return SmtpNotificationSender()
    return LogNotificationSender()
