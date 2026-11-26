"""Clientes: los sistemas que usan el chat, sus fuentes y su credencial."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.panel.access import ADDITION, CHANGE, go, log, panel_view, require
from apps.permissions.forms import RoleForm
from apps.permissions.views import client_roles

from .filters import ClientFilter
from .forms import ClientForm
from .models import Client


@panel_view("clients.view_client")
def client_list(request):
    clients = Client.objects.annotate(
        role_count=Count("roles", distinct=True),
        source_count=Count("sources", distinct=True),
    ).order_by("name")
    filter = ClientFilter(request.GET, queryset=clients)

    page = Paginator(filter.qs, 20).get_page(request.GET.get("page"))
    context = {"page": page, "filter": filter, "section": "clients"}
    if request.htmx:
        return render(request, "panel/clients/_list.html", context)
    return render(request, "panel/clients/list.html", context)


@panel_view("clients.view_client")
def client_form(request, pk=None):
    client = get_object_or_404(Client, pk=pk) if pk else None
    form = ClientForm(request.POST or None, instance=client)

    if request.method == "POST":
        require(request, "clients.change_client" if client else "clients.add_client")
        if form.is_valid():
            saved = form.save()
            if client:
                log(request, saved, CHANGE, f"Modificado: {', '.join(form.changed_data)}")
            else:
                log(request, saved, ADDITION, "Creado desde el panel")
            messages.success(request, f"Cliente «{saved.name}» guardado.")
            return go(request, reverse("panel:client_detail", args=[saved.pk]))

    context = {"form": form, "client": client, "section": "clients"}
    if request.htmx:
        return render(request, "panel/clients/_form.html", context)
    return render(request, "panel/clients/form.html", context)


@panel_view("clients.view_client")
def client_detail(request, pk):
    client = get_object_or_404(Client, pk=pk)
    context = {
        "client": client,
        "sources": client.sources.order_by("name"),
        "roles": client_roles(client),
        "role_form": RoleForm(client=client),
        "section": "clients",
    }
    return render(request, "panel/clients/detail.html", context)


@require_POST
@panel_view("clients.change_client")
def client_credential(request, pk):
    """Genera una credencial nueva e invalida la anterior. El valor se muestra solo aquí."""
    client = get_object_or_404(Client, pk=pk)
    credential = client.rotate_credential()
    # En el registro queda el hecho, nunca el valor.
    log(request, client, CHANGE, "Credencial generada (la anterior quedó invalidada)")
    context = {"client": client, "credential": credential}
    response = render(request, "panel/clients/_credential.html", context)
    response["Cache-Control"] = "no-store"
    return response
