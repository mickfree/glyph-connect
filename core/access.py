"""Permiso efectivo de un mensaje, como datos simples. No depende de Django."""

from __future__ import annotations

from dataclasses import dataclass

from core.sql_validation import AllowedSchema, SourceDialect


@dataclass(frozen=True)
class SourceAccess:
    """Lo que un rol puede leer de una fuente, con los límites de esa fuente.

    Es el único dato de acceso que reciben el flujo de consulta, la validación y la ejecución.
    """

    source: str
    dialect: SourceDialect
    max_rows: int
    timeout_seconds: int
    allowed: AllowedSchema
