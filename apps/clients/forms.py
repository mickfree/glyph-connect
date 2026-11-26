"""Formularios de los clientes."""

from urllib.parse import urlsplit

from django import forms

from .models import Client


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["name", "slug", "is_active", "allowed_origins", "sources"]
        widgets = {
            "allowed_origins": forms.Textarea(attrs={"rows": 3}),
            "sources": forms.CheckboxSelectMultiple,
        }

    def clean_allowed_origins(self) -> str:
        """Cada línea debe ser un origen exacto: esquema, servidor y puerto, sin ruta."""
        origins = []
        for line in self.cleaned_data["allowed_origins"].splitlines():
            origin = line.strip().rstrip("/")
            if not origin:
                continue
            parts = urlsplit(origin)
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise forms.ValidationError(f"«{origin}» no es un origen: usa http:// o https://.")
            if parts.path or parts.query or parts.fragment or "*" in origin:
                raise forms.ValidationError(
                    f"«{origin}»: un origen no lleva ruta ni comodines. Ejemplo: https://app.pe"
                )
            origins.append(origin)
        return "\n".join(dict.fromkeys(origins))
