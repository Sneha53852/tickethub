"""URL configuration for event-show-service."""

from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from catalog.views import health_view
from core.metrics import metrics_view

urlpatterns = [
    re_path(r"^health/?$", health_view, name="health"),
    re_path(r"^metrics/?$", metrics_view, name="metrics"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("", include("catalog.urls")),
]
