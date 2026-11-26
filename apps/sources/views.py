"""Fuentes de datos: alta, edición, prueba de conexión y registro de tablas."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.panel.access import ADDITION, CHANGE, DELETION, go, log, panel_view, require
from apps.permissions.models import TablePermission
from core.execution import ExecutionError, check_connection

from .filters import SourceFilter, SourceTableFilter
from .forms import DataSourceForm
from .models import DataSource, SourceTable
from .services import sync_schema


@panel_view("sources.view_datasource")
def source_list(request):
    sources = DataSource.objects.annotate(
        table_count=Count("tables", distinct=True),
        client_count=Count("clients", distinct=True),
    ).order_by("name")
    filter = SourceFilter(request.GET, queryset=sources)

    page = Paginator(filter.qs, 20).get_page(request.GET.get("page"))
    context = {"page": page, "filter": filter, "section": "sources"}
    if request.htmx:
        return render(request, "panel/sources/_list.html", context)
    return render(request, "panel/sources/list.html", context)


@panel_view("sources.view_datasource")
def source_form(request, pk=None):
    source = get_object_or_404(DataSource, pk=pk) if pk else None
    form = DataSourceForm(request.POST or None, instance=source)

    if request.method == "POST":
        require(request, "sources.change_datasource" if source else "sources.add_datasource")
        if form.is_valid():
            saved = form.save()
            if source:
                # Solo los nombres de los campos: el valor de la clave nunca se registra.
                log(request, saved, CHANGE, f"Modificado: {', '.join(form.changed_data)}")
            else:
                log(request, saved, ADDITION, "Creada desde el panel")
            messages.success(request, f"Fuente «{saved.name}» guardada.")
            return go(request, reverse("panel:source_detail", args=[saved.pk]))

    context = {"form": form, "source": source, "section": "sources"}
    if request.htmx:
        return render(request, "panel/sources/_form.html", context)
    return render(request, "panel/sources/form.html", context)


@panel_view("sources.view_datasource")
def source_detail(request, pk):
    source = get_object_or_404(DataSource, pk=pk)
    tables = source.tables.annotate(
        column_count=Count("columns", distinct=True),
        role_count=Count("permissions", distinct=True),
    ).order_by("name")
    filter = SourceTableFilter(request.GET, queryset=tables)

    page = Paginator(filter.qs, 30).get_page(request.GET.get("page"))
    context = {
        "source": source,
        "page": page,
        "filter": filter,
        "total_tables": source.tables.count(),
        "permission_count": TablePermission.objects.filter(table__source=source).count(),
        "clients": source.clients.order_by("name"),
        "section": "sources",
    }
    if request.htmx:
        return render(request, "panel/sources/_tables.html", context)
    return render(request, "panel/sources/detail.html", context)


@panel_view("sources.view_datasource")
def table_columns(request, pk):
    """Columnas de una tabla, para desplegarlas dentro del listado."""
    table = get_object_or_404(SourceTable.objects.select_related("source"), pk=pk)
    context = {"table": table, "columns": table.columns.all()}
    return render(request, "panel/sources/_columns.html", context)


@require_POST
@panel_view("sources.delete_datasource")
def source_delete(request, pk):
    """Borra una fuente con sus tablas registradas y los permisos dados sobre ellas."""
    source = get_object_or_404(DataSource, pk=pk)
    name = source.name
    log(request, source, DELETION, "Borrada desde el panel, con sus tablas y permisos")
    source.delete()
    messages.success(request, f"Fuente «{name}» borrada.")
    return go(request, reverse("panel:source_list"))


@require_POST
@panel_view("sources.view_datasource")
def source_test(request, pk):
    """Prueba la conexión con una consulta fija, en solo lectura."""
    source = get_object_or_404(DataSource, pk=pk)
    try:
        elapsed_ms = check_connection(source.connection())
    except ExecutionError as error:
        # El texto de estos errores nunca contiene la clave.
        messages.error(request, f"No se pudo conectar con «{source.name}»: {error}")
    else:
        messages.success(request, f"Conexión correcta en solo lectura ({elapsed_ms} ms).")
    # Sin contenido: el resultado sale como aviso flotante (apps/panel/toasts.py).
    return HttpResponse()


@require_POST
@panel_view("sources.add_sourcetable")
def source_sync(request, pk):
    """Registra las tablas y columnas de la fuente. No borra ni concede acceso."""
    source = get_object_or_404(DataSource, pk=pk)
    prefix = request.POST.get("prefix", "").strip()
    context = {"source": source, "prefix": prefix}
    try:
        result = sync_schema(source, prefix)
    except ExecutionError as error:
        messages.error(request, f"No se pudo leer la fuente: {error}")
    else:
        context["result"] = result
        filtered = f" que empiezan con «{prefix}»" if prefix else ""
        messages.success(
            request,
            f"Se leyeron {result.tables_read} tablas{filtered}. "
            f"Nuevas: {result.new_tables} tablas y {result.new_columns} columnas.",
        )
        log(
            request, source, CHANGE,
            f"Esquema sincronizado: {result.new_tables} tablas y "
            f"{result.new_columns} columnas nuevas",
        )  # fmt: skip

    # El resumen sale como aviso; aquí solo queda lo que hay que leer con calma (tablas que
    # ya no están en la fuente).
    response = render(request, "panel/sources/_sync_result.html", context)
    # El listado de tablas de la página escucha este evento y se vuelve a cargar.
    response["HX-Trigger"] = "tables-changed"
    return response
