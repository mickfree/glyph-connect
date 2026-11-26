"""Rutas del panel. Cada app aporta las suyas; todas quedan bajo el espacio `panel:`."""

from django.urls import include, path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("", include("apps.sources.urls")),
    path("", include("apps.clients.urls")),
    path("", include("apps.permissions.urls")),
    path("", include("apps.audit.urls")),
    path("", include("apps.llm.urls")),
    path("", include("apps.playground.urls")),
]
