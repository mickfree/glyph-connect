"""Roles de un cliente y permisos de cada rol: qué tablas y columnas puede leer."""

from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.clients.models import Client
from apps.panel.access import ADDITION, CHANGE, DELETION, log, panel_view, require
from apps.sources.models import SourceTable

from .filters import RoleTableFilter
from .forms import RoleForm
from .models import Role, TablePermission


@require_POST
@panel_view("permissions.add_role")
def role_create(request, pk):
    client = get_object_or_404(Client, pk=pk)
    form = RoleForm(request.POST, client=client)
    if form.is_valid():
        role = form.save()
        log(request, role, ADDITION, "Creado desde el panel")
        form = RoleForm(client=client)

    context = {"client": client, "roles": client_roles(client), "role_form": form}
    return render(request, "panel/clients/_roles.html", context)


@require_POST
@panel_view("permissions.delete_role")
def role_delete(request, pk):
    """Borra un rol con sus permisos. Los tokens de ese rol dejan de poder consultar."""
    role = get_object_or_404(Role.objects.select_related("client"), pk=pk)
    client = role.client
    log(request, role, DELETION, "Borrado desde el panel, con sus permisos")
    role.delete()

    context = {
        "client": client,
        "roles": client_roles(client),
        "role_form": RoleForm(client=client),
    }
    return render(request, "panel/clients/_roles.html", context)


def client_roles(client: Client):
    """Roles de un cliente con cuántas tablas tiene permitidas cada uno."""
    return client.roles.annotate(table_count=Count("table_permissions")).order_by("name")


@panel_view("permissions.view_tablepermission")
def role_permissions(request, pk):
    role = get_object_or_404(Role.objects.select_related("client"), pk=pk)
    # Solo las fuentes asignadas al cliente: sobre las demás no hay nada que marcar.
    sources = list(role.client.sources.order_by("name"))
    source = next((s for s in sources if str(s.pk) == request.GET.get("source")), None)
    source = source or (sources[0] if sources else None)

    tables = SourceTable.objects.none()
    if source:
        tables = source.tables.annotate(column_count=Count("columns")).order_by("name")

    filter = RoleTableFilter(request.GET, queryset=tables, role=role)

    page = Paginator(filter.qs, 25).get_page(request.GET.get("page"))
    _attach_permissions(role, page.object_list)

    context = {
        "role": role,
        "client": role.client,
        "sources": sources,
        "source": source,
        "page": page,
        "filter": filter,
        "granted_total": role.table_permissions.count(),
        "section": "clients",
    }
    if request.htmx:
        return render(request, "panel/permissions/_tables.html", context)
    return render(request, "panel/permissions/role.html", context)


@panel_view("permissions.view_tablepermission")
def table_permission(request, role_pk, table_pk):
    """Fila de una tabla en la matriz: verla, abrir su editor o guardar el permiso."""
    role = get_object_or_404(Role.objects.select_related("client"), pk=role_pk)
    table = get_object_or_404(
        SourceTable.objects.annotate(column_count=Count("columns")), pk=table_pk
    )
    # Una tabla de una fuente que el cliente no tiene asignada no se puede conceder.
    if not role.client.sources.filter(pk=table.source_id).exists():
        raise Http404

    permission = TablePermission.objects.filter(role=role, table=table).first()
    columns = list(table.columns.all())

    if request.method == "POST":
        require(request, "permissions.change_tablepermission")
        mode = request.POST.get("mode")
        # Solo cuentan las columnas de esta tabla, se envíe lo que se envíe.
        chosen = [c for c in columns if str(c.pk) in request.POST.getlist("columns")]
        if mode == "all":
            permission = permission or TablePermission.objects.create(role=role, table=table)
            permission.all_columns = True
            permission.save()
            permission.columns.clear()
            summary = "todas las columnas"
        elif mode == "some" and chosen:
            permission = permission or TablePermission.objects.create(role=role, table=table)
            permission.all_columns = False
            permission.save()
            permission.columns.set(chosen)
            summary = "columnas " + ", ".join(c.name for c in chosen)
        else:
            # «Sin acceso», o «algunas» sin ninguna marcada: no queda permiso.
            if permission:
                permission.delete()
            permission = None
            summary = "sin acceso"
        log(request, role, CHANGE, f"Permiso sobre {table}: {summary}")

    _attach_permissions(role, [table])
    context = {"role": role, "table": table}
    if request.method == "GET" and request.GET.get("edit"):
        context["columns"] = columns
        context["chosen"] = (
            set(permission.columns.values_list("pk", flat=True)) if permission else set()
        )
        return render(request, "panel/permissions/_editor.html", context)
    return render(request, "panel/permissions/_row.html", context)


def _attach_permissions(role: Role, tables) -> None:
    """Deja en cada tabla `permission` (o None) y `granted_count`, con una sola consulta."""
    permissions = {
        permission.table_id: permission
        for permission in TablePermission.objects.filter(role=role, table__in=tables).annotate(
            chosen_count=Count("columns")
        )
    }
    for table in tables:
        table.permission = permissions.get(table.pk)
        if table.permission is None:
            table.granted_count = 0
        elif table.permission.all_columns:
            table.granted_count = table.column_count
        else:
            table.granted_count = table.permission.chosen_count
