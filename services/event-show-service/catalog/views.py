"""DRF views and health endpoint for event-show-service."""

from __future__ import annotations

from uuid import UUID

from django.db import connections
from django.http import HttpRequest, HttpResponse, JsonResponse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import EventStatus
from catalog.repositories import CatalogRepository
from catalog.serializers import (
    EventCreateSerializer,
    EventDTOSerializer,
    EventUpdateSerializer,
    SeatBulkCreateSerializer,
    SeatDTOSerializer,
    ShowCreateSerializer,
    ShowDTOSerializer,
    ShowTransitionSerializer,
    ShowUpdateSerializer,
    VenueCreateSerializer,
    VenueDTOSerializer,
)
from catalog.services import CatalogService
from core.auth import AuthenticatedPrincipal, IsAdminRole
from core.exceptions import DomainError


def health_view(request: HttpRequest) -> JsonResponse:
    connections["default"].ensure_connection()
    return JsonResponse({"status": "ok", "service": "event-show-service"})


def _is_admin(request: Request) -> bool:
    return isinstance(request.user, AuthenticatedPrincipal) and request.user.has_role("ADMIN")


class EventListCreateView(APIView):
    def get_permissions(self) -> list[object]:
        if self.request.method == "POST":
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses=EventDTOSerializer(many=True))
    def get(self, request: Request) -> Response:
        include_all = _is_admin(request) and request.query_params.get("include_all") == "true"
        qs = (
            CatalogRepository.list_all_events()
            if include_all
            else CatalogRepository.list_published_events()
        )
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = EventDTOSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(request=EventCreateSerializer, responses={201: EventDTOSerializer})
    def post(self, request: Request) -> Response:
        serializer = EventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = CatalogService().create_event(serializer.validated_data)
        return Response(EventDTOSerializer(event).data, status=status.HTTP_201_CREATED)


class EventDetailView(APIView):
    def get_permissions(self) -> list[object]:
        if self.request.method in ("PATCH", "PUT"):
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses=EventDTOSerializer)
    def get(self, request: Request, event_id: UUID) -> Response:
        event = CatalogService().get_event_or_404(
            event_id,
            include_unpublished=_is_admin(request),
        )
        return Response(EventDTOSerializer(event).data)

    @extend_schema(request=EventUpdateSerializer, responses=EventDTOSerializer)
    def patch(self, request: Request, event_id: UUID) -> Response:
        serializer = EventUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = CatalogService().update_event(event_id, serializer.validated_data)
        return Response(EventDTOSerializer(event).data)


class EventPublishView(APIView):
    permission_classes = [IsAdminRole]

    @extend_schema(request=None, responses=EventDTOSerializer)
    def post(self, request: Request, event_id: UUID) -> Response:
        event = CatalogService().transition_event(event_id, EventStatus.PUBLISHED)
        return Response(EventDTOSerializer(event).data)


class EventCancelView(APIView):
    permission_classes = [IsAdminRole]

    @extend_schema(request=None, responses=EventDTOSerializer)
    def post(self, request: Request, event_id: UUID) -> Response:
        event = CatalogService().transition_event(event_id, EventStatus.CANCELLED)
        return Response(EventDTOSerializer(event).data)


class EventPosterView(APIView):
    parser_classes = [MultiPartParser]

    def get_permissions(self) -> list[object]:
        if self.request.method == "POST":
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, event_id: UUID) -> HttpResponse:
        service = CatalogService()
        if request.query_params.get("mode") == "presigned":
            event = service.get_event_or_404(event_id, include_unpublished=_is_admin(request))
            if not event.poster_key:
                return service.get_poster(
                    event_id, include_unpublished=_is_admin(request)
                )  # raises
            url = service.poster_storage.get_presigned_url(event.poster_key)
            return JsonResponse({"poster_key": event.poster_key, "presigned_url": url})
        obj = service.get_poster(event_id, include_unpublished=_is_admin(request))
        response = HttpResponse(obj.content, content_type=obj.content_type)
        response["X-Poster-Key"] = obj.key
        return response

    @extend_schema(
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {"file": {"type": "string", "format": "binary"}},
            }
        },
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, event_id: UUID) -> Response:
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise DomainError(400, "MISSING_FILE", "Multipart form field 'file' is required.")
        result = CatalogService().upload_poster(
            event_id=event_id,
            content=uploaded.read(),
            content_type=uploaded.content_type or "",
        )
        return Response(result, status=status.HTTP_200_OK)


class VenueListCreateView(APIView):
    def get_permissions(self) -> list[object]:
        if self.request.method == "POST":
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses=VenueDTOSerializer(many=True))
    def get(self, request: Request) -> Response:
        qs = CatalogRepository.list_venues()
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(VenueDTOSerializer(page, many=True).data)

    @extend_schema(request=VenueCreateSerializer, responses={201: VenueDTOSerializer})
    def post(self, request: Request) -> Response:
        serializer = VenueCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        venue = CatalogService().create_venue(serializer.validated_data)
        return Response(VenueDTOSerializer(venue).data, status=status.HTTP_201_CREATED)


class VenueDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=VenueDTOSerializer)
    def get(self, request: Request, venue_id: UUID) -> Response:
        venue = CatalogService().get_venue_or_404(venue_id)
        return Response(VenueDTOSerializer(venue).data)


class VenueSeatsView(APIView):
    def get_permissions(self) -> list[object]:
        if self.request.method == "POST":
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses=SeatDTOSerializer(many=True))
    def get(self, request: Request, venue_id: UUID) -> Response:
        CatalogService().get_venue_or_404(venue_id)
        seats = CatalogRepository.list_venue_seats(venue_id)
        return Response({"seats": SeatDTOSerializer(seats, many=True).data})

    @extend_schema(request=SeatBulkCreateSerializer, responses={201: SeatDTOSerializer(many=True)})
    def post(self, request: Request, venue_id: UUID) -> Response:
        serializer = SeatBulkCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        seats = CatalogService().add_seats_to_venue(venue_id, serializer.validated_data["seats"])
        return Response(
            {"seats": SeatDTOSerializer(seats, many=True).data},
            status=status.HTTP_201_CREATED,
        )


class ShowListCreateView(APIView):
    def get_permissions(self) -> list[object]:
        if self.request.method == "POST":
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses=ShowDTOSerializer(many=True))
    def get(self, request: Request) -> Response:
        event_id_raw = request.query_params.get("event_id")
        event_id = UUID(event_id_raw) if event_id_raw else None
        qs = CatalogRepository.list_shows(event_id=event_id)
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(ShowDTOSerializer(page, many=True).data)

    @extend_schema(request=ShowCreateSerializer, responses={201: ShowDTOSerializer})
    def post(self, request: Request) -> Response:
        serializer = ShowCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        show = CatalogService().create_show(serializer.validated_data)
        return Response(ShowDTOSerializer(show).data, status=status.HTTP_201_CREATED)


class ShowDetailView(APIView):
    def get_permissions(self) -> list[object]:
        if self.request.method in ("PATCH", "PUT"):
            return [IsAdminRole()]
        return [AllowAny()]

    @extend_schema(responses=ShowDTOSerializer)
    def get(self, request: Request, show_id: UUID) -> Response:
        show = CatalogService().get_show_or_404(show_id)
        return Response(ShowDTOSerializer(show).data)

    @extend_schema(request=ShowUpdateSerializer, responses=ShowDTOSerializer)
    def patch(self, request: Request, show_id: UUID) -> Response:
        serializer = ShowUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        show = CatalogService().update_show(show_id, serializer.validated_data)
        return Response(ShowDTOSerializer(show).data)


class ShowTransitionView(APIView):
    permission_classes = [IsAdminRole]

    @extend_schema(request=ShowTransitionSerializer, responses=ShowDTOSerializer)
    def post(self, request: Request, show_id: UUID) -> Response:
        serializer = ShowTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        show = CatalogService().transition_show(show_id, serializer.validated_data["target_status"])
        return Response(ShowDTOSerializer(show).data)


class ShowSeatsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, show_id: UUID) -> Response:
        payload = CatalogService().get_show_seats_availability(show_id)
        return Response(payload)
