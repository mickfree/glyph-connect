"""Rutas de los modelos de IA dentro del panel. Las incluye `apps.panel.urls`."""

from django.urls import path

from . import views

urlpatterns = [
    path("models/", views.profile_list, name="profile_list"),
    path("models/new/", views.profile_form, name="profile_create"),
    path("models/<int:pk>/edit/", views.profile_form, name="profile_edit"),
    path("models/available/", views.profile_models, name="profile_models"),
    path("models/<int:pk>/available/", views.profile_models, name="profile_models"),
    path("models/<int:pk>/delete/", views.profile_delete, name="profile_delete"),
]
