"""Pydantic v2 DTO schemas for notification-service."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    booking_id: str
    customer_id: str
    channel: str
    recipient: str
    subject: str
    body: str
    status: str
    provider_reference: str | None
    error_message: str | None
    created_at: datetime
    sent_at: datetime | None
