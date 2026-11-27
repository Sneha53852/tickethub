"""Django ORM models for event-show-service (ST-01, ST-03, ST-04, ST-48)."""

from __future__ import annotations

import uuid

from django.db import models


class EventStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    PUBLISHED = "PUBLISHED", "Published"
    CANCELLED = "CANCELLED", "Cancelled"


class ShowStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Scheduled"
    OPEN = "OPEN", "Open"
    SOLD_OUT = "SOLD_OUT", "Sold Out"
    CANCELLED = "CANCELLED", "Cancelled"
    COMPLETED = "COMPLETED", "Completed"


class SeatCategory(models.TextChoices):
    REGULAR = "REGULAR", "Regular"
    PREMIUM = "PREMIUM", "Premium"
    VIP = "VIP", "VIP"


class Event(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=64, default="MOVIE")
    duration_minutes = models.PositiveIntegerField(default=120)
    status = models.CharField(
        max_length=20,
        choices=EventStatus.choices,
        default=EventStatus.DRAFT,
    )
    poster_key = models.CharField(max_length=512, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "events"
        ordering = ["-created_at"]


class Venue(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    city = models.CharField(max_length=128)
    address = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "venues"
        ordering = ["name"]


class Seat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="seats")
    row = models.CharField(max_length=16)
    seat_number = models.PositiveIntegerField()
    category = models.CharField(
        max_length=20,
        choices=SeatCategory.choices,
        default=SeatCategory.REGULAR,
    )

    class Meta:
        db_table = "seats"
        ordering = ["row", "seat_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "row", "seat_number"],
                name="uq_venue_row_seat_number",
            )
        ]

    @property
    def label(self) -> str:
        return f"{self.row}-{self.seat_number}"


class Show(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="shows")
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="shows")
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    ticket_price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(
        max_length=20,
        choices=ShowStatus.choices,
        default=ShowStatus.SCHEDULED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "shows"
        ordering = ["start_time"]
