"""Pydantic v2 DTO schemas for booking-service."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BookingCreateRequest(BaseModel):
    show_id: UUID
    seat_ids: list[UUID] = Field(min_length=1, max_length=20)


class BookingSeatDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seat_id: str
    seat_label: str
    unit_price: Decimal
    status: str


class BookingDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    show_id: str
    status: str
    total_amount: Decimal
    currency: str
    seat_count: int
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
    seats: list[BookingSeatDTO]


class SeatStatesResponse(BaseModel):
    show_id: str
    seat_states: dict[str, str]
