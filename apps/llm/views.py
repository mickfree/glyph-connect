"""Modelos de IA: qué proveedor y qué modelo usa cada cliente en cada paso del chat."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.panel.access import ADDITION, CHANGE, DELETION, go, log, panel_view, require

from .forms import MODEL_FIELDS, ModelProfileForm
from .models import DEFAULT_MODELS, DEFAULT_PROVIDER, KEY_VARIABLES, TASK_LABELS, ModelProfile


@panel_view("llm.view_modelprofile")
def profile_list(request):
    profiles = list(ModelProfile.objects.select_related("client").order_by("client__name"))
    context = {
        # El perfil por defecto va primero.
        "profiles": sorted(profiles, key=lambda profile: profile.client_id is not None),
        "has_default": any(profile.client_id is None for profile in profiles),
        "factory_models": DEFAULT_MODELS,
        "factory_variable": KEY_VARIABLES[DEFAULT_PROVIDER],
        "task_labels": TASK_LABELS,
        "section": "models",
    }
    return render(request, "panel/models/list.html", context)


@panel_view("llm.view_modelprofile")
def profile_form(request, pk=None):
    profile = get_object_or_404(ModelProfile, pk=pk) if pk else None
    form = ModelProfileForm(request.POST or None, instance=profile)

    if request.method == "POST":
        require(request, "llm.change_modelprofile" if profile else "llm.add_modelprofile")
        if form.is_valid():
            saved = form.save()
            if profile:
                # Solo los nombres de los campos: el valor de la clave nunca se registra.
                log(request, saved, CHANGE, f"Modificado: {', '.join(form.changed_data)}")
            else:
                log(request, saved, ADDITION, "Creado desde el panel")
            messages.success(request, f"{saved} guardado.")
            return go(request, reverse("panel:profile_list"))

    context = {"form": form, "profile": profile, "section": "models"}
    if request.htmx:
        return render(request, "panel/models/_form.html", context)
    return render(request, "panel/models/form.html", context)


@require_POST
@panel_view("llm.view_modelprofile")
def profile_models(request, pk=None):
    """Los campos de modelo con la lista del proveedor elegido en el formulario.

    El formulario la pide al cargarse y al cambiar el proveedor o la clave. Recibe el formulario
    entero, pero solo devuelve los campos de modelo: la clave escrita nunca vuelve a la página.
    """
    profile = get_object_or_404(ModelProfile, pk=pk) if pk else None
    provider = request.POST.get("provider", "")
    if provider not in KEY_VARIABLES:
        provider = profile.provider if profile else DEFAULT_PROVIDER
    # Sin validar: un formulario a medio llenar no debe mostrar errores aquí.
    initial = {field: request.POST.get(field, "") for field in MODEL_FIELDS}
    form = ModelProfileForm(instance=profile, initial=initial)
    form.offer_models(provider, form.key_for(provider, request.POST.get("api_key", "").strip()))
    context = {"form": form, "profile": profile, "refresh": True}
    return render(request, "panel/models/_model_fields.html", context)


@require_POST
@panel_view("llm.delete_modelprofile")
def profile_delete(request, pk):
    """Borra un perfil. Sus clientes pasan a usar el perfil por defecto, o el de fábrica."""
    profile = get_object_or_404(ModelProfile, pk=pk)
    name = str(profile)
    log(request, profile, DELETION, "Borrado desde el panel")
    profile.delete()
    messages.success(request, f"{name} borrado.")
    return go(request, reverse("panel:profile_list"))
