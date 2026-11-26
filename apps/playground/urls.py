"""Rutas de la zona de pruebas dentro del panel. Las incluye `apps.panel.urls`."""

from django.urls import path

from . import views

urlpatterns = [
    path("playground/", views.playground, name="playground"),
    path("playground/stream/", views.playground_stream, name="playground_stream"),
    path("playground/reset/", views.playground_reset, name="playground_reset"),
]
