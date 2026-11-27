"""Business logic layer for event-show-service."""

from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError

from catalog.clients import BookingServiceClient
from catalog.models import Event, EventStatus, Seat, Show, ShowStatus, Venue
from catalog.repositories import CatalogRepository
from catalog.storage import PosterStorage, StoredObject, get_poster_storage
from core.exceptions import DomainError
from core.metrics import EVENTS_CREATED_TOTAL, SHOWS_CREATED_TOTAL

ALLOWED_EVENT_TRANSITIONS: dict[str, set[str]] = {
    EventStatus.DRAFT: {EventStatus.PUBLISHED},
    EventStatus.PUBLISHED: {EventStatus.CANCELLED},
    EventStatus.CANCELLED: set(),
}

ALLOWED_SHOW_TRANSITIONS: dict[str, set[str]] = {
    ShowStatus.SCHEDULED: {ShowStatus.OPEN},
    ShowStatus.OPEN: {ShowStatus.SOLD_OUT, ShowStatus.CANCELLED, ShowStatus.COMPLETED},
    ShowStatus.SOLD_OUT: set(),
    ShowStatus.CANCELLED: set(),
    ShowStatus.COMPLETED: set(),
}

ALLOWED_POSTER_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


class CatalogService:
    def __init__(
        self,
        booking_client: BookingServiceClient | None = None,
        poster_storage: PosterStorage | None = None,
    ) -> None:
        self.booking_client = booking_client or BookingServiceClient()
        self.poster_storage = poster_storage or get_poster_storage()

    def create_event(self, data: dict[str, Any]) -> Event:
        event = CatalogRepository.create_event(data)
        EVENTS_CREATED_TOTAL.inc()
        return event

    def get_event_or_404(self, event_id: UUID, *, include_unpublished: bool = False) -> Event:
        event = CatalogRepository.get_event(event_id)
        if event is None:
            raise DomainError(404, "EVENT_NOT_FOUND", f"Event {event_id} was not found.")
        if not include_unpublished and event.status != EventStatus.PUBLISHED:
            raise DomainError(404, "EVENT_NOT_FOUND", f"Event {event_id} was not found.")
        return event

    def update_event(self, event_id: UUID, data: dict[str, Any]) -> Event:
        event = self.get_event_or_404(event_id, include_unpublished=True)
        for field, value in data.items():
            setattr(event, field, value)
        return CatalogRepository.save_event(event)

    def transition_event(self, event_id: UUID, target_status: str) -> Event:
        event = self.get_event_or_404(event_id, include_unpublished=True)
        allowed = ALLOWED_EVENT_TRANSITIONS.get(event.status, set())
        if target_status not in allowed:
            raise DomainError(
                422,
                "INVALID_STATE_TRANSITION",
                f"Cannot transition event from {event.status} to {target_status}.",
                details={"current_status": event.status, "target_status": target_status},
            )
        event.status = target_status
        return CatalogRepository.save_event(event)

    def create_venue(self, data: dict[str, Any]) -> Venue:
        return CatalogRepository.create_venue(data)

    def get_venue_or_404(self, venue_id: UUID) -> Venue:
        venue = CatalogRepository.get_venue(venue_id)
        if venue is None:
            raise DomainError(404, "VENUE_NOT_FOUND", f"Venue {venue_id} was not found.")
        return venue

    def add_seats_to_venue(self, venue_id: UUID, seats_data: list[dict[str, Any]]) -> list[Seat]:
        venue = self.get_venue_or_404(venue_id)
        try:
            return CatalogRepository.create_seats(venue, seats_data)
        except IntegrityError as exc:
            raise DomainError(
                409,
                "DUPLICATE_SEAT",
                "One or more seats already exist in this venue.",
            ) from exc

    def create_show(self, data: dict[str, Any]) -> Show:
        event = self.get_event_or_404(data["event_id"], include_unpublished=True)
        venue = self.get_venue_or_404(data["venue_id"])
        show = CatalogRepository.create_show(
            {
                "event": event,
                "venue": venue,
                "start_time": data["start_time"],
                "end_time": data["end_time"],
                "ticket_price": data["ticket_price"],
                "currency": data["currency"],
            }
        )
        SHOWS_CREATED_TOTAL.inc()
        return show

    def get_show_or_404(self, show_id: UUID) -> Show:
        show = CatalogRepository.get_show(show_id)
        if show is None:
            raise DomainError(404, "SHOW_NOT_FOUND", f"Show {show_id} was not found.")
        return show

    def update_show(self, show_id: UUID, data: dict[str, Any]) -> Show:
        show = self.get_show_or_404(show_id)
        new_start = data.get("start_time", show.start_time)
        new_end = data.get("end_time", show.end_time)
        if new_end <= new_start:
            raise DomainError(
                400,
                "INVALID_SHOW_TIMES",
                "end_time must be after start_time.",
            )
        for field, value in data.items():
            if field == "currency" and value is not None:
                value = value.upper()
            setattr(show, field, value)
        return CatalogRepository.save_show(show)

    def transition_show(self, show_id: UUID, target_status: str) -> Show:
        show = self.get_show_or_404(show_id)
        allowed = ALLOWED_SHOW_TRANSITIONS.get(show.status, set())
        if target_status not in allowed:
            raise DomainError(
                422,
                "INVALID_STATE_TRANSITION",
                f"Cannot transition show from {show.status} to {target_status}.",
                details={"current_status": show.status, "target_status": target_status},
            )
        show.status = target_status
        return CatalogRepository.save_show(show)

    def get_show_seats_availability(self, show_id: UUID) -> dict[str, Any]:
        show = self.get_show_or_404(show_id)
        seats = list(CatalogRepository.list_venue_seats(show.venue_id))
        result = self.booking_client.get_seat_states(show_id)

        seat_items = []
        for seat in seats:
            if result.degraded:
                seat_status = "UNKNOWN"
            else:
                seat_status = result.seat_states.get(str(seat.id), "AVAILABLE")
            seat_items.append(
                {
                    "seat_id": str(seat.id),
                    "row": seat.row,
                    "seat_number": seat.seat_number,
                    "label": seat.label,
                    "category": seat.category,
                    "status": seat_status,
                }
            )
        return {
            "show_id": str(show.id),
            "venue_id": str(show.venue_id),
            "degraded": result.degraded,
            "seats": seat_items,
        }

    def upload_poster(
        self,
        event_id: UUID,
        content: bytes,
        content_type: str,
    ) -> dict[str, Any]:
        event = self.get_event_or_404(event_id, include_unpublished=True)
        ext = ALLOWED_POSTER_TYPES.get(content_type)
        if ext is None:
            raise DomainError(
                400,
                "INVALID_FILE_TYPE",
                "Poster must be image/jpeg, image/png, or image/webp.",
                details={"content_type": content_type},
            )
        if not content:
            raise DomainError(400, "EMPTY_FILE", "Poster file cannot be empty.")
        if len(content) > settings.POSTER_MAX_BYTES:
            raise DomainError(
                413,
                "FILE_TOO_LARGE",
                f"Poster exceeds maximum size of {settings.POSTER_MAX_BYTES} bytes.",
                details={"max_bytes": settings.POSTER_MAX_BYTES, "size_bytes": len(content)},
            )
        key = f"posters/{event.id}/{uuid.uuid4()}{ext}"
        self.poster_storage.put_poster(key=key, content=content, content_type=content_type)
        event.poster_key = key
        CatalogRepository.save_event(event)
        return {
            "event_id": str(event.id),
            "poster_key": key,
            "content_type": content_type,
            "size_bytes": len(content),
        }

    def get_poster(self, event_id: UUID, *, include_unpublished: bool = False) -> StoredObject:
        event = self.get_event_or_404(event_id, include_unpublished=include_unpublished)
        if not event.poster_key:
            raise DomainError(404, "POSTER_NOT_FOUND", "Event has no poster uploaded.")
        obj = self.poster_storage.get_poster(event.poster_key)
        if obj is None:
            raise DomainError(404, "POSTER_NOT_FOUND", "Poster object not found in storage.")
        return obj
