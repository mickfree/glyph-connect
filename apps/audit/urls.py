"""Rutas de la auditoría dentro del panel. Las incluye `apps.panel.urls`."""

from django.urls import path

from . import views

urlpatterns = [
    path("audit/", views.question_list, name="question_list"),
    path("audit/<int:pk>/", views.question_detail, name="question_detail"),
    path("audit/exchanges/", views.exchange_list, name="exchange_list"),
]
