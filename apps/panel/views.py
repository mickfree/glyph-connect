"""Inicio del panel: estado de la configuración y actividad reciente."""

from django.db.models import Count
from django.shortcuts import render

from apps.audit.models import QuestionLog, TokenExchangeFailure
from apps.clients.models import Client
from apps.permissions.models import Role
from apps.sources.models import DataSource

from .access import panel_view


@panel_view()
def dashboard(request):
    # Lo que está a medio configurar: con esto, un cliente o un rol todavía no puede consultar.
    pending = {
        "clients_without_credential": Client.objects.filter(
            is_active=True, credential_hash__isnull=True
        ),
        "clients_without_sources": Client.objects.filter(is_active=True, sources__isnull=True),
        "sources_without_tables": DataSource.objects.filter(is_active=True, tables__isnull=True),
        "roles_without_permissions": Role.objects.filter(
            table_permissions__isnull=True
        ).select_related("client"),
    }
    context = {
        "counts": {
            "sources": DataSource.objects.count(),
            "clients": Client.objects.count(),
            "roles": Role.objects.count(),
            "questions": QuestionLog.objects.count(),
        },
        "pending": pending,
        "has_pending": any(queryset.exists() for queryset in pending.values()),
        "outcomes": QuestionLog.objects.values("outcome").annotate(total=Count("id")),
        "recent_questions": QuestionLog.objects.all()[:6],
        "recent_failures": TokenExchangeFailure.objects.all()[:4],
        "section": "dashboard",
    }
    return render(request, "panel/dashboard.html", context)
