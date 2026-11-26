"""Formulario del perfil de modelos."""

import os

from django import forms
from django.conf import settings
from django.utils.text import capfirst

from core import llm, secrets
from core.llm import TASKS

from .available import available_models
from .models import KEY_VARIABLES, MODEL_PREFIX, RECOMMENDED_MODELS, TASK_LABELS, ModelProfile

MODEL_FIELDS = [f"{task}_model" for task in TASKS]


class ModelProfileForm(forms.ModelForm):
    # Solo escritura: nunca se rellena con la clave guardada (render_value=False).
    api_key = forms.CharField(
        label="clave de API",
        required=False,
        strip=True,
        max_length=512,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = ModelProfile
        fields = [
            "client", "provider", "api_key", "rewrite_model", "select_tables_model",
            "generate_sql_model", "fix_sql_model", "answer_model", "rows_can_leave",
        ]  # fmt: skip

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].empty_label = "Perfil por defecto (clientes sin perfil propio)"
        self.fields["client"].widget.attrs["data-search"] = ""
        key = self.fields["api_key"]
        if self.instance.has_stored_key:
            key.help_text = (
                "Hay una clave guardada, cifrada. Déjalo vacío para conservarla o escribe otra "
                "para reemplazarla."
            )
        else:
            key.help_text = (
                "Se guarda cifrada y no se vuelve a mostrar. Vacío: se usa la variable de "
                "entorno del proveedor, si está definida en el servidor."
            )
        for task in TASKS:
            field = self.fields[f"{task}_model"]
            # Van bajo el título «Modelo de cada paso»: basta con decir el paso.
            field.label = capfirst(TASK_LABELS[task])
            field.help_text = "Vacío: el recomendado del proveedor."

        # Lista de modelos del proveedor, si se pudo leer; con ella los campos son desplegables.
        self.available: list[llm.ModelInfo] | None = None
        # Por qué no hay lista, para mostrarlo junto a los campos.
        self.models_note = ""

    @property
    def model_fields(self):
        return [self[name] for name in MODEL_FIELDS]

    @property
    def other_fields(self):
        return [field for field in self.visible_fields() if field.name not in MODEL_FIELDS]

    def key_for(self, provider: str, typed_key: str = "") -> str:
        """La clave con que se leerá la lista: la escrita, la guardada o la del entorno."""
        if typed_key:
            return typed_key
        if self.instance.pk and self.instance.provider == provider:
            try:
                return self.instance.api_key()
            except secrets.SecretsError:
                return ""
        return os.environ.get(KEY_VARIABLES[provider], "")

    def offer_models(self, provider: str, api_key: str) -> None:
        """Pide la lista al proveedor y convierte los campos de modelo en desplegables.

        Si no se puede (sin clave, clave incorrecta, sin red), los campos siguen siendo texto
        y `models_note` dice por qué.
        """
        recommended = RECOMMENDED_MODELS[provider]
        for task in TASKS:
            self.fields[f"{task}_model"].help_text = f"Vacío: {recommended[task]}."
        if not api_key:
            self.models_note = (
                "Escribe la clave de API para elegir el modelo de la lista de los disponibles."
            )
            return
        try:
            self.available = available_models(provider, api_key)
        except llm.LLMError as error:
            self.models_note = (
                f"No se pudo leer la lista de modelos ({error}). Revisa la clave o escribe el "
                "nombre a mano."
            )
            return

        offered = [(model.id, f"{model.name} · {model.id}") for model in self.available]
        known = {model.id for model in self.available}
        for task in TASKS:
            name = f"{task}_model"
            field = self.fields[name]
            # Sin pasar por self[name]: Django guardaría el campo con la ayuda de antes.
            if self.is_bound:
                current = self.data.get(name, "")
            else:
                current = self.get_initial_for_field(field, name) or ""
            choices = [("", f"Recomendado ({recommended[task]})"), *offered]
            if current and current not in known:
                # Se muestra para no perderlo en silencio; al guardar se pide cambiarlo.
                choices.append((current, f"{current} (no disponible con esta clave)"))
            # data-search: lista con buscador (static/panel/app.js).
            field.widget = forms.Select(choices=choices, attrs={"data-search": ""})
            field.help_text = ""

    def clean(self):
        cleaned = super().clean()
        provider = cleaned.get("provider")
        client = cleaned.get("client")

        if client is None and "client" not in self.errors:
            others = ModelProfile.objects.filter(client__isnull=True).exclude(pk=self.instance.pk)
            if others.exists():
                self.add_error(
                    "client", "Ya existe un perfil por defecto: edítalo o elige un cliente."
                )

        api_key = cleaned.get("api_key")
        if api_key:
            # Se cifra aquí para avisar en el formulario si falta la llave de cifrado.
            try:
                self._encrypted = secrets.encrypt(api_key, settings.GLYPH_SECRETS_KEYS)
            except secrets.SecretsError as error:
                self.add_error("api_key", f"No se puede guardar la clave: {error}")
        elif self.instance.has_stored_key and "provider" in self.changed_data:
            self.add_error(
                "api_key", "Cambiaste de proveedor: escribe la clave de API del nuevo proveedor."
            )

        if provider and "api_key" not in self.errors:
            self.offer_models(provider, self.key_for(provider, api_key or ""))
        if self.available is not None:
            known = {model.id for model in self.available}
            for field in MODEL_FIELDS:
                value = cleaned.get(field)
                if value and value not in known:
                    self.add_error(field, "Este modelo no está disponible con esta clave de API.")
        elif provider:
            # Sin lista no se puede comprobar el nombre: al menos que sea del proveedor.
            prefix = MODEL_PREFIX[provider]
            for task in TASKS:
                field = f"{task}_model"
                value = cleaned.get(field)
                if value and not value.startswith(prefix):
                    self.add_error(
                        field,
                        f"No parece un modelo de este proveedor (empiezan con «{prefix}»). "
                        "Déjalo vacío para usar el recomendado.",
                    )
        return cleaned

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.cleaned_data.get("api_key"):
            profile.api_key_encrypted = self._encrypted
            profile.api_key_env_var = ""
        if commit:
            profile.save()
        return profile
