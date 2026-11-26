"""La zona de pruebas no guarda nada propio: este modelo solo existe para colgarle su permiso."""

from django.db import models


class Playground(models.Model):
    class Meta:
        # Sin tabla. Quien tiene el permiso ve filas reales de las fuentes con el rol que elija,
        # así que se concede aparte de los permisos de configuración.
        managed = False
        default_permissions = ()
        permissions = [("use_playground", "Puede usar la zona de pruebas")]
        verbose_name = "zona de pruebas"
        verbose_name_plural = "zona de pruebas"
