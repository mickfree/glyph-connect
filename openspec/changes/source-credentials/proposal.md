# Propuesta: clave de la fuente desde el panel, cifrada

Estado: **construido a pedido del usuario; valores propuestos pendientes de confirmar**.

Modifica una regla de `core-access-foundation` (`execution`: «Credenciales fuera de la base») y
una de `config-panel` («Fuentes»).

## Por qué

Hasta ahora la clave de una fuente solo podía estar en una variable de entorno, y la base de Glyph
guardaba el nombre de esa variable. Agregar o cambiar una fuente exigía entrar al servidor, editar
el `.env` y reiniciar, aunque el resto de la configuración ya se hace desde el panel.

Guardar la clave cifrada en la base permite dar de alta una fuente completa desde el panel. La
llave que cifra sigue fuera de la base, en el entorno: un respaldo de la base de Glyph, por sí
solo, sigue sin servir para entrar a ninguna fuente.

## Qué cambia

- Una fuente tiene su clave de una de dos formas: **guardada cifrada** en la base de Glyph, o en
  una **variable de entorno** cuyo nombre se registra (como hasta ahora). Nunca las dos.
- El formulario de fuente del panel tiene un campo de clave de solo escritura: se escribe, pero no
  se vuelve a mostrar. Ya no tiene el campo de variable de entorno.
- La ficha de una fuente tiene un botón para borrarla.
- Hay una llave maestra en el entorno, `GLYPH_SECRETS_KEY`, y dos comandos: uno para generarla y
  otro para volver a cifrar las claves al rotarla.

## Lo que no cambia en seguridad

Quien entra al servidor de Glyph puede leer las claves de las fuentes, antes y después: antes
leía una variable por fuente, ahora lee la llave maestra y descifra. El cifrado protege la base
(respaldos, volcados, lecturas indebidas), no un servidor comprometido.

## Decidido por el usuario

- La clave se escribe desde el panel y se guarda cifrada.
- La llave maestra vive en el entorno; el campo es de solo escritura.
- El formulario del panel **no** muestra el campo de variable de entorno.
- Una fuente se puede borrar desde el panel. Esto reemplaza lo propuesto en `config-panel`
  («no se borran fuentes: se desactivan»). Los clientes siguen sin borrarse desde el panel.

## Propuesto, sin confirmar

- La variable de entorno por fuente sigue existiendo en el modelo y en el admin, para las fuentes
  que ya la usan y para quien no quiera guardar nada en la base. Escribir la clave en el panel la
  reemplaza.
- Borrar una fuente borra también sus tablas registradas y los permisos de los roles sobre ellas;
  la confirmación dice cuántos son y qué clientes la usan. La auditoría no se toca.

- Cifrado Fernet (AES-128-CBC con HMAC-SHA256) de la librería `cryptography`, que ya era
  dependencia por la firma de tokens.
- `GLYPH_SECRETS_KEY` admite varias llaves separadas por coma: la primera cifra, todas descifran.
  Eso permite rotar sin dejar de leer las claves ya guardadas.
- Sin `GLYPH_SECRETS_KEY`, el panel no acepta claves y lo dice; las fuentes con variable de entorno
  siguen funcionando.
- El registro de cambios anota que la clave cambió, nunca su valor.
- El admin de Django no permite escribir la clave: solo muestra si hay una guardada.

## Fuera del alcance

- Claves de API de los proveedores de modelos (`chat-pipeline`, capacidad `llm`): siguen propuestas
  solo por variable de entorno. Si se quiere lo mismo para ellas, se reutiliza `core/secrets.py`.
- Gestores de secretos externos (Secret Manager, Vault).
- Cifrar otros campos de la base.

## Preguntas abiertas

1. ¿Dónde se guarda la llave maestra en producción y quién la respalda? Si se pierde, hay que
   volver a escribir la clave de cada fuente.
2. ¿Se exige segundo factor a quien puede cambiar la clave de una fuente? (Misma pregunta que en
   `panel-login`.)
