"""Rutas de los clientes dentro del panel. Las incluye `apps.panel.urls`."""

from django.urls import path

from . import views

urlpatterns = [
    path("clients/", views.client_list, name="client_list"),
    path("clients/new/", views.client_form, name="client_create"),
    path("clients/<int:pk>/", views.client_detail, name="client_detail"),
    path("clients/<int:pk>/edit/", views.client_form, name="client_edit"),
    path("clients/<int:pk>/credential/", views.client_credential, name="client_credential"),
]
