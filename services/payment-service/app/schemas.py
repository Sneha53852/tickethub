"""Pydantic v2 DTO schemas for payment-service."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PaymentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_id: UUID
    simulate_outcome: Literal["SUCCESS", "FAILED"] | None = None


class PaymentDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    booking_id: str
    customer_id: str
    amount: Decimal
    currency: str
    provider: str
    provider_order_id: str | None
    provider_payment_id: str | None
    status: str
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class WebhookAckResponse(BaseModel):
    status: str
    event_id: str
    payment_id: str | None = None
