"""Fuentes de datos que Glyph puede consultar, y el esquema registrado de cada una."""

from django.conf import settings
from django.contrib import admin
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from core import secrets
from core.execution import SourceConnection, UnreadableCredential
from core.sql_validation import SourceDialect


class DataSource(models.Model):
    """Una base de datos externa. Glyph la consulta siempre en solo lectura."""

    class Engine(models.TextChoices):
        # Los valores coinciden con core.sql_validation.SourceDialect.
        POSTGRES = "postgres", "PostgreSQL"
        MYSQL_57 = "mysql57", "MySQL 5.7"
        MYSQL_8 = "mysql8", "MySQL 8"

    name = models.SlugField(
        "nombre",
        unique=True,
        help_text="Identificador corto, por ejemplo: extranet.",
    )
    engine = models.CharField("motor", max_length=20, choices=Engine.choices)
    host = models.CharField("servidor", max_length=255)
    port = models.PositiveIntegerField("puerto")
    database = models.CharField("base de datos", max_length=128)
    username = models.CharField(
        "usuario",
        max_length=128,
        help_text="Debe ser un usuario de solo lectura.",
    )
    password_env_var = models.CharField(
        "variable de entorno de la clave",
        max_length=128,
        blank=True,
        validators=[
            RegexValidator(
                r"^[A-Z][A-Z0-9_]*$",
                "Usa mayúsculas, números y guion bajo. Ejemplo: EXTRANET_DB_PASSWORD.",
            )
        ],
        help_text="Solo si la clave está en una variable de entorno del servidor: su nombre.",
    )
    # Clave escrita desde el panel, cifrada con la llave de GLYPH_SECRETS_KEY. Nunca en claro.
    password_encrypted = models.TextField("clave cifrada", blank=True, editable=False)
    timeout_seconds = models.PositiveIntegerField(
        "tiempo máximo por consulta (s)", default=10, validators=[MinValueValidator(1)]
    )
    max_rows = models.PositiveIntegerField(
        "máximo de filas", default=200, validators=[MinValueValidator(1)]
    )
    max_connections = models.PositiveIntegerField(
        "máximo de conexiones", default=5, validators=[MinValueValidator(1)]
    )
    is_active = models.BooleanField("activa", default=True)
    created_at = models.DateTimeField("creada", auto_now_add=True)
    updated_at = models.DateTimeField("modificada", auto_now=True)

    class Meta:
        verbose_name = "fuente de datos"
        verbose_name_plural = "fuentes de datos"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def dialect(self) -> SourceDialect:
        return SourceDialect(self.engine)

    @property
    @admin.display(description="clave guardada", boolean=True)
    def has_stored_password(self) -> bool:
        return bool(self.password_encrypted)

    def set_password(self, password: str) -> None:
        """Guarda la clave cifrada. Una fuente usa la clave guardada o la variable, no las dos."""
        self.password_encrypted = secrets.encrypt(password, settings.GLYPH_SECRETS_KEYS)
        self.password_env_var = ""

    def clear_password(self) -> None:
        self.password_encrypted = ""

    def connection(self) -> SourceConnection:
        """Datos de conexión para `core.execution`.

        La clave guardada se descifra aquí y solo viaja en memoria; la de una variable de
        entorno se lee al consultar.
        """
        password = ""
        if self.password_encrypted:
            try:
                password = secrets.decrypt(self.password_encrypted, settings.GLYPH_SECRETS_KEYS)
            except secrets.SecretsError as error:
                raise UnreadableCredential(
                    f"No se pudo leer la clave guardada de la fuente '{self.name}': {error}"
                ) from None
        return SourceConnection(
            password=password,
            name=self.name,
            dialect=self.dialect,
            host=self.host,
            port=self.port,
            database=self.database,
            username=self.username,
            password_env_var=self.password_env_var,
            timeout_seconds=self.timeout_seconds,
            max_rows=self.max_rows,
            max_connections=self.max_connections,
        )


class SourceTable(models.Model):
    """Una tabla de la fuente que Glyph conoce. Lo que no se registra no existe para Glyph."""

    source = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="tables", verbose_name="fuente"
    )
    name = models.CharField(
        "nombre",
        max_length=128,
        help_text="Exactamente como está en la base, respetando mayúsculas y minúsculas.",
    )

    class Meta:
        verbose_name = "tabla"
        verbose_name_plural = "tablas"
        ordering = ["source__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["source", "name"], name="unique_table_per_source")
        ]

    def __str__(self) -> str:
        return f"{self.source.name}.{self.name}"


class SourceColumn(models.Model):
    table = models.ForeignKey(
        SourceTable, on_delete=models.CASCADE, related_name="columns", verbose_name="tabla"
    )
    name = models.CharField("nombre", max_length=128)

    class Meta:
        verbose_name = "columna"
        verbose_name_plural = "columnas"
        ordering = ["table", "id"]
        constraints = [
            models.UniqueConstraint(fields=["table", "name"], name="unique_column_per_table")
        ]

    def __str__(self) -> str:
        return f"{self.table.name}.{self.name}"
