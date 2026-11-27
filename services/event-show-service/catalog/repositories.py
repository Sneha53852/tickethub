"""Repository layer for event-show-service."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.db.models import QuerySet

from catalog.models import Event, EventStatus, Seat, Show, Venue


class CatalogRepository:
    @staticmethod
    def list_published_events() -> QuerySet[Event]:
        return Event.objects.filter(status=EventStatus.PUBLISHED)

    @staticmethod
    def list_all_events() -> QuerySet[Event]:
        return Event.objects.all()

    @staticmethod
    def get_event(event_id: UUID) -> Event | None:
        return Event.objects.filter(id=event_id).first()

    @staticmethod
    def create_event(data: dict[str, Any]) -> Event:
        return Event.objects.create(**data)

    @staticmethod
    def save_event(event: Event) -> Event:
        event.save()
        return event

    @staticmethod
    def list_venues() -> QuerySet[Venue]:
        return Venue.objects.all()

    @staticmethod
    def get_venue(venue_id: UUID) -> Venue | None:
        return Venue.objects.filter(id=venue_id).first()

    @staticmethod
    def create_venue(data: dict[str, Any]) -> Venue:
        return Venue.objects.create(**data)

    @staticmethod
    def list_venue_seats(venue_id: UUID) -> QuerySet[Seat]:
        return Seat.objects.filter(venue_id=venue_id).order_by("row", "seat_number")

    @staticmethod
    def create_seats(venue: Venue, seats_data: list[dict[str, Any]]) -> list[Seat]:
        objs = [Seat(venue=venue, **item) for item in seats_data]
        return Seat.objects.bulk_create(objs)

    @staticmethod
    def list_shows(event_id: UUID | None = None) -> QuerySet[Show]:
        qs = Show.objects.select_related("event", "venue")
        if event_id is not None:
            qs = qs.filter(event_id=event_id)
        return qs

    @staticmethod
    def get_show(show_id: UUID) -> Show | None:
        return Show.objects.select_related("event", "venue").filter(id=show_id).first()

    @staticmethod
    def create_show(data: dict[str, Any]) -> Show:
        return Show.objects.create(**data)

    @staticmethod
    def save_show(show: Show) -> Show:
        show.save()
        return show
