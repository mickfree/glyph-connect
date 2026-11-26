"""Clientes: los sistemas que consumen el chat (Centro de Control, un portal, etc.)."""

from __future__ import annotations

import hashlib
import secrets

from django.db import models
from django.utils import timezone


class Client(models.Model):
    name = models.CharField("nombre", max_length=120)
    slug = models.SlugField(
        "identificador",
        unique=True,
        help_text="Identificador corto que viaja en el token, por ejemplo: centro-control.",
    )
    is_active = models.BooleanField(
        "activo",
        default=True,
        help_text="Un cliente inactivo no puede pedir tokens ni consultar.",
    )
    allowed_origins = models.TextField(
        "orígenes permitidos",
        blank=True,
        help_text="Uno por línea, con esquema y puerto. Ejemplo: http://localhost:5173",
    )
    # Lista manual de fuentes que este cliente puede usar. Lo no marcado está denegado.
    sources = models.ManyToManyField(
        "sources.DataSource",
        verbose_name="fuentes permitidas",
        related_name="clients",
        blank=True,
    )
    # De la credencial solo se guarda su hash. El valor se muestra una única vez, al generarla.
    credential_hash = models.CharField(max_length=64, unique=True, null=True, editable=False)
    credential_rotated_at = models.DateTimeField(
        "credencial generada el", null=True, editable=False
    )
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("modificado", auto_now=True)

    class Meta:
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def origin_list(self) -> list[str]:
        return [line.strip() for line in self.allowed_origins.splitlines() if line.strip()]

    def rotate_credential(self) -> str:
        """Genera una credencial nueva, invalida la anterior y devuelve el valor en claro.

        Es la única vez que el valor existe fuera del sistema del cliente: no se puede recuperar.
        """
        credential = f"glyph_{secrets.token_urlsafe(32)}"
        self.credential_hash = hash_credential(credential)
        self.credential_rotated_at = timezone.now()
        self.save(update_fields=["credential_hash", "credential_rotated_at", "updated_at"])
        return credential

    @classmethod
    def from_credential(cls, credential: str) -> Client | None:
        """Devuelve el cliente activo dueño de esa credencial, o None."""
        if not credential:
            return None
        return cls.objects.filter(
            credential_hash=hash_credential(credential), is_active=True
        ).first()


def hash_credential(credential: str) -> str:
    # La credencial es aleatoria y de 256 bits: un hash rápido es suficiente, no hace falta
    # uno lento como para una contraseña elegida por una persona.
    return hashlib.sha256(credential.encode()).hexdigest()
