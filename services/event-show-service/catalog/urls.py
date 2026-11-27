"""URL routes for event-show-service catalog endpoints."""

from django.urls import re_path

from catalog.views import (
    EventCancelView,
    EventDetailView,
    EventListCreateView,
    EventPosterView,
    EventPublishView,
    ShowDetailView,
    ShowListCreateView,
    ShowSeatsView,
    ShowTransitionView,
    VenueDetailView,
    VenueListCreateView,
    VenueSeatsView,
)

urlpatterns = [
    re_path(r"^events/?$", EventListCreateView.as_view(), name="event-list-create"),
    re_path(r"^events/(?P<event_id>[0-9a-f-]+)/?$", EventDetailView.as_view(), name="event-detail"),
    re_path(
        r"^events/(?P<event_id>[0-9a-f-]+)/publish/?$",
        EventPublishView.as_view(),
        name="event-publish",
    ),
    re_path(
        r"^events/(?P<event_id>[0-9a-f-]+)/cancel/?$",
        EventCancelView.as_view(),
        name="event-cancel",
    ),
    re_path(
        r"^events/(?P<event_id>[0-9a-f-]+)/poster/?$",
        EventPosterView.as_view(),
        name="event-poster",
    ),
    re_path(r"^venues/?$", VenueListCreateView.as_view(), name="venue-list-create"),
    re_path(r"^venues/(?P<venue_id>[0-9a-f-]+)/?$", VenueDetailView.as_view(), name="venue-detail"),
    re_path(
        r"^venues/(?P<venue_id>[0-9a-f-]+)/seats/?$",
        VenueSeatsView.as_view(),
        name="venue-seats",
    ),
    re_path(r"^shows/?$", ShowListCreateView.as_view(), name="show-list-create"),
    re_path(r"^shows/(?P<show_id>[0-9a-f-]+)/?$", ShowDetailView.as_view(), name="show-detail"),
    re_path(
        r"^shows/(?P<show_id>[0-9a-f-]+)/transition/?$",
        ShowTransitionView.as_view(),
        name="show-transition",
    ),
    re_path(
        r"^shows/(?P<show_id>[0-9a-f-]+)/seats/?$",
        ShowSeatsView.as_view(),
        name="show-seats",
    ),
]
