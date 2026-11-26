"""Roles de cada cliente y qué tablas y columnas puede leer cada uno. Denegado por defecto."""

from django.db import models


class Role(models.Model):
    """Nombre de rol tal como lo envía el cliente. Los usuarios viven en el sistema del cliente."""

    client = models.ForeignKey(
        "clients.Client", on_delete=models.CASCADE, related_name="roles", verbose_name="cliente"
    )
    name = models.CharField(
        "nombre",
        max_length=80,
        help_text="Exactamente como lo envía el cliente, por ejemplo: Operador.",
    )

    class Meta:
        verbose_name = "rol"
        verbose_name_plural = "roles"
        ordering = ["client__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["client", "name"], name="unique_role_per_client")
        ]

    def __str__(self) -> str:
        return f"{self.client.name} · {self.name}"


class TablePermission(models.Model):
    """Permite a un rol leer una tabla. Sin columnas marcadas, la tabla sigue sin ser visible."""

    role = models.ForeignKey(
        Role, on_delete=models.CASCADE, related_name="table_permissions", verbose_name="rol"
    )
    table = models.ForeignKey(
        "sources.SourceTable",
        on_delete=models.CASCADE,
        related_name="permissions",
        verbose_name="tabla",
    )
    # «Todas» es una opción que se elige; no es el valor por omisión.
    all_columns = models.BooleanField(
        "todas las columnas",
        default=False,
        help_text="Incluye también las columnas que se registren más adelante en esta tabla.",
    )
    columns = models.ManyToManyField(
        "sources.SourceColumn",
        verbose_name="columnas permitidas",
        related_name="permissions",
        blank=True,
        help_text="Se ignora si «todas las columnas» está marcado.",
    )

    class Meta:
        verbose_name = "permiso de tabla"
        verbose_name_plural = "permisos de tabla"
        ordering = ["role", "table"]
        constraints = [
            models.UniqueConstraint(fields=["role", "table"], name="unique_table_per_role")
        ]

    def __str__(self) -> str:
        return f"{self.role} → {self.table}"
