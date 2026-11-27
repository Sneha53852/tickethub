"""DRF Serializers (DTOs) for event-show-service (ST-02)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from catalog.models import Event, Seat, SeatCategory, Show, ShowStatus, Venue


class EventCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    category = serializers.CharField(max_length=64, required=False, default="MOVIE")
    duration_minutes = serializers.IntegerField(min_value=1, required=False, default=120)


class EventUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    category = serializers.CharField(max_length=64, required=False)
    duration_minutes = serializers.IntegerField(min_value=1, required=False)


class EventDTOSerializer(serializers.ModelSerializer):
    class Meta:
        model = Event
        fields = [
            "id",
            "title",
            "description",
            "category",
            "duration_minutes",
            "status",
            "poster_key",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class VenueCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    city = serializers.CharField(max_length=128)
    address = serializers.CharField(required=False, allow_blank=True, default="")


class VenueDTOSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        fields = ["id", "name", "city", "address", "created_at", "updated_at"]
        read_only_fields = fields


class SeatInputSerializer(serializers.Serializer):
    row = serializers.CharField(max_length=16)
    seat_number = serializers.IntegerField(min_value=1)
    category = serializers.ChoiceField(
        choices=SeatCategory.values,
        required=False,
        default=SeatCategory.REGULAR,
    )


class SeatBulkCreateSerializer(serializers.Serializer):
    seats = SeatInputSerializer(many=True, min_length=1)


class SeatDTOSerializer(serializers.ModelSerializer):
    venue_id = serializers.UUIDField(source="venue.id", read_only=True)
    label = serializers.CharField(read_only=True)

    class Meta:
        model = Seat
        fields = ["id", "venue_id", "row", "seat_number", "label", "category"]
        read_only_fields = fields


class ShowCreateSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    venue_id = serializers.UUIDField()
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField()
    ticket_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    currency = serializers.CharField(max_length=3, required=False, default="INR")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["end_time"] <= attrs["start_time"]:
            raise serializers.ValidationError({"end_time": "end_time must be after start_time."})
        attrs["currency"] = attrs["currency"].upper()
        return attrs


class ShowUpdateSerializer(serializers.Serializer):
    start_time = serializers.DateTimeField(required=False)
    end_time = serializers.DateTimeField(required=False)
    ticket_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
    )
    currency = serializers.CharField(max_length=3, required=False)


class ShowTransitionSerializer(serializers.Serializer):
    target_status = serializers.ChoiceField(choices=ShowStatus.values)


class ShowDTOSerializer(serializers.ModelSerializer):
    event_id = serializers.UUIDField(source="event.id", read_only=True)
    event_status = serializers.CharField(source="event.status", read_only=True)
    venue_id = serializers.UUIDField(source="venue.id", read_only=True)

    class Meta:
        model = Show
        fields = [
            "id",
            "event_id",
            "event_status",
            "venue_id",
            "start_time",
            "end_time",
            "ticket_price",
            "currency",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
