"""Rutas de las fuentes dentro del panel. Las incluye `apps.panel.urls`."""

from django.urls import path

from . import views

urlpatterns = [
    path("sources/", views.source_list, name="source_list"),
    path("sources/new/", views.source_form, name="source_create"),
    path("sources/<int:pk>/", views.source_detail, name="source_detail"),
    path("sources/<int:pk>/edit/", views.source_form, name="source_edit"),
    path("sources/<int:pk>/delete/", views.source_delete, name="source_delete"),
    path("sources/<int:pk>/test/", views.source_test, name="source_test"),
    path("sources/<int:pk>/sync/", views.source_sync, name="source_sync"),
    path("tables/<int:pk>/columns/", views.table_columns, name="table_columns"),
]
