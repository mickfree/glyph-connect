"""Formularios de los roles."""

from django import forms

from apps.clients.models import Client

from .models import Role


class RoleForm(forms.ModelForm):
    class Meta:
        model = Role
        fields = ["name"]

    def __init__(self, *args, client: Client, **kwargs):
        super().__init__(*args, **kwargs)
        self.client = client
        self.fields["name"].widget.attrs["placeholder"] = "Nombre del rol, tal como lo envía"

    def clean_name(self) -> str:
        name = self.cleaned_data["name"].strip()
        if Role.objects.filter(client=self.client, name=name).exists():
            raise forms.ValidationError("Ese rol ya está registrado para este cliente.")
        return name

    def save(self, commit: bool = True) -> Role:
        self.instance.client = self.client
        return super().save(commit)
