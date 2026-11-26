"""Rutas de roles y permisos dentro del panel. Las incluye `apps.panel.urls`."""

from django.urls import path

from . import views

urlpatterns = [
    path("clients/<int:pk>/roles/", views.role_create, name="role_create"),
    path("roles/<int:pk>/", views.role_permissions, name="role_permissions"),
    path("roles/<int:pk>/delete/", views.role_delete, name="role_delete"),
    path(
        "roles/<int:role_pk>/tables/<int:table_pk>/",
        views.table_permission,
        name="table_permission",
    ),
]
