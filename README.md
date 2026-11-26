<p align="center">
  <img src="static/panel/logo.svg" alt="Logo de Glyph" width="96">
</p>

<h1 align="center">Glyph</h1>

<p align="center"><strong>Pregunta en tus palabras. Responde con tus datos.</strong></p>

Glyph es un servicio de chat que responde preguntas en lenguaje natural consultando las bases de
datos de la empresa. Un usuario escribe «¿cuántos equipos tenemos disponibles en el almacén de
Arequipa?» y Glyph escribe el SQL, lo valida, lo ejecuta en solo lectura y devuelve la respuesta
con su tabla de datos.

Lo importante es **quién puede ver qué**: cada pregunta se responde con los permisos del rol de
quien pregunta, hasta el nivel de tabla y columna. Un vendedor no ve los contratos de los
empleados aunque lo pida de mil formas, porque esos datos nunca llegan al modelo ni a la consulta.

---

## Para qué sirve

- **Dar acceso a los datos sin hacer reportes a medida.** Gerencia, ventas o almacén preguntan
  directamente, en vez de pedirle a sistemas un reporte nuevo cada vez.
- **Integrarse en sistemas existentes.** Un ERP, una extranet o un portal agregan un chat sobre
  sus propios datos con una API: Glyph no reemplaza esos sistemas, se conecta a sus bases.
- **Controlar y auditar.** Cada pregunta queda registrada con su SQL, su resultado y su costo, y
  los permisos se administran desde un panel.

## Cómo funciona

```
 Sistema cliente (ERP, portal…)                        Glyph
 ─────────────────────────────                         ─────
 1. Su backend pide un token  ── POST /api/token ──►   verifica la credencial del cliente
    para el usuario y su rol                           y que el rol exista
                              ◄── token (15 min) ──

 2. El usuario pregunta       ── POST /api/chat ───►   ┌ reescribe la pregunta          (modelo)
                                                       │ elige tablas permitidas        (modelo)
                                                       │ genera el SQL                  (modelo)
                                                       │ valida el SQL contra permisos  (código)
                                                       │ ejecuta en solo lectura        (fuente)
                                                       └ redacta la respuesta           (modelo)
                              ◄── eventos en vivo ──   avance · respuesta · tabla de datos
```

Los modelos pueden ser de **Anthropic (Claude)** o **Google (Gemini)**, configurables por cliente
y por paso.

### Seguridad, por capas

Ninguna capa confía en la anterior:

1. **El modelo solo ve lo permitido.** Recibe los nombres de las tablas y columnas que el rol
   puede ver; lo demás no existe para él.
2. **El SQL se valida con código, no con el modelo.** Antes de ejecutarse se analiza la consulta:
   solo `SELECT`, solo tablas y columnas permitidas, sin funciones peligrosas. Si el modelo se
   equivoca o lo engañan, la consulta se rechaza.
3. **La fuente se lee con un usuario de solo lectura**, con tiempo máximo y tope de filas.
4. **Las filas no salen de Glyph** hacia el proveedor del modelo, salvo que se habilite por
   perfil. Tampoco se guardan: ni en la auditoría ni en las conversaciones.
5. **La identidad sale solo del token**, firmado por Glyph. Nada del cuerpo de la petición puede
   cambiar quién pregunta ni con qué rol.
6. **Las claves se guardan cifradas** (de las fuentes y de los proveedores de modelos).

---

## Puesta en marcha

Requisitos: Docker. Todo corre en contenedores: la aplicación, su PostgreSQL y un MySQL
desechable que solo usan las pruebas.

```bash
cp .env.example .env                      # en Windows: copy .env.example .env
docker compose up -d --build
docker compose exec web python manage.py makemigrations
docker compose exec web python manage.py migrate
```

Claves que el servicio necesita (una sola vez):

```bash
# Llave que cifra las claves de las fuentes y de los modelos. Pega el resultado en
# GLYPH_SECRETS_KEY del .env y respáldala fuera de la base: sin ella no se pueden leer.
docker compose exec web python manage.py generate_secrets_key

# Clave con la que Glyph firma los tokens de chat (queda en keys/, fuera de git).
docker compose exec web python manage.py generate_token_key

# Tu cuenta para entrar al panel. No hay registro público.
docker compose exec web python manage.py createsuperuser
```

Reinicia para que tome el `.env` (`docker compose up -d web`) y entra a
**http://localhost:8001/accounts/login/**. El puerto se cambia en `docker-compose.yml`.

> Las migraciones no se versionan (ver `.gitignore`): cada entorno las genera con
> `makemigrations` antes de `migrate`. El contenedor aplica las pendientes al arrancar.

---

## Configurarlo, paso a paso

Todo se hace desde el panel (`/panel/`).

### 1. Registrar una fuente de datos

**Fuentes → Nueva fuente.** PostgreSQL o MySQL, siempre con un usuario de base de datos **de solo
lectura**. Por ejemplo, en PostgreSQL:

```sql
CREATE ROLE glyph_readonly LOGIN PASSWORD '...';
ALTER ROLE glyph_readonly SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE mi_base TO glyph_readonly;
GRANT USAGE ON SCHEMA public TO glyph_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO glyph_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO glyph_readonly;
```

La clave se escribe en el formulario y se guarda cifrada. Si la base corre en tu máquina y Glyph
en Docker, el servidor es `host.docker.internal`.

Luego, en la ficha de la fuente, **Leer tablas de la fuente** registra sus tablas y columnas (o
con `manage.py sync_source_schema <fuente> [--prefix ...]`). Registrar no da acceso a nadie.

### 2. Crear el cliente y sus roles

**Clientes y roles.** Un cliente es el sistema que usará el chat (tu ERP, por ejemplo). Se le
asignan las fuentes que puede usar y sus roles, **con los mismos nombres que usa ese sistema**
(por ejemplo `COMERCIAL`, `DEP_ALMACEN`): son los que enviará al pedir un token.

### 3. Dar permisos a cada rol

En cada rol, **Permisos**: qué tablas puede consultar y, dentro de cada tabla, todas las columnas
o solo algunas. Lo no marcado está denegado.

### 4. Configurar los modelos

**Modelos → Nuevo perfil.** Proveedor (Claude o Gemini), su clave de API y, si quieres, el modelo
de cada paso, elegido de la lista de modelos disponibles para esa clave. Vacío usa los
recomendados. Aquí también se decide si las filas pueden enviarse al proveedor para que redacte
la respuesta: desmarcado, la respuesta es una tabla con una frase fija y ningún dato sale.

Un perfil sin cliente es el **perfil por defecto**; un cliente puede tener el suyo.

### 5. Probar en la zona de pruebas

**Zona de pruebas.** Eliges cliente y rol y preguntas como lo haría ese usuario. Se ve cada paso
en vivo: la pregunta reescrita, las tablas elegidas, el SQL, su validación, las filas, los
modelos usados y los tokens gastados. También acepta SQL escrito a mano (sin modelos), útil para
comprobar qué ve cada rol. Requiere el permiso «Puede usar la zona de pruebas».

### 6. Generar la credencial del cliente

En el admin (`/admin/` → Clientes → acción «Generar credencial nueva»). **Se muestra una sola vez**:
guárdala en el backend del sistema cliente, nunca en el navegador.

---

## Conectar otro sistema (API)

### 1. El backend pide un token para el usuario

Siempre de servidor a servidor: si la petición trae cabecera `Origin` (un navegador), se rechaza.

```http
POST /api/token
Authorization: Bearer <credencial del cliente>
Content-Type: application/json

{"user_id": "42", "role": "COMERCIAL"}
```

```json
{"token": "eyJ...", "expires_in": 900}
```

### 2. Se pregunta con ese token

Desde el backend o desde el navegador. Desde el navegador, el origen debe estar en **orígenes
permitidos** del cliente.

```http
POST /api/chat
Authorization: Bearer <token>
Content-Type: application/json

{"message": "¿Cuántos equipos hay en el almacén de Arequipa?", "conversation_id": null}
```

Sin `conversation_id` empieza una conversación nueva; para preguntas de seguimiento («¿y en
Lima?») se reenvía el id que llega en el primer evento.

La respuesta llega en vivo como `text/event-stream`:

| Evento | Datos |
|---|---|
| `conversation` | `{"id"}` de la conversación |
| `progress` | `{"stage"}`, en qué anda. Nunca incluye SQL ni nombres de tablas |
| `answer` | `{"text"}`, la respuesta |
| `done` | `{"outcome", "columns", "rows", "truncated", "question_id", "conversation_id"}` |
| `error` | `{"message"}`, genérico; cierra el flujo |

Ejemplo para leerlo en JavaScript (es POST, así que se usa `fetch`, no `EventSource`):

```js
const response = await fetch("https://glyph.ejemplo.com/api/chat", {
  method: "POST",
  headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
  body: JSON.stringify({ message, conversation_id: conversationId }),
});
const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
let buffer = "";
for (;;) {
  const { value, done } = await reader.read();
  if (done) break;
  buffer += value;
  const blocks = buffer.split("\n\n");
  buffer = blocks.pop();
  for (const block of blocks) {
    const event = block.match(/^event: (.*)$/m)[1];
    const data = JSON.parse(block.match(/^data: (.*)$/m)[1]);
    // event: conversation | progress | answer | done | error
  }
}
```

Otros endpoints:

| Endpoint | Para qué |
|---|---|
| `GET /api/me` | Con el token, devuelve con qué identidad se atendería. Útil al integrar |
| `GET /api/health` | Para saber si el servicio está vivo |
| `GET /api/docs` | Documentación interactiva de la API |

Códigos de error de `/api/chat`: `401` sin token o token vencido · `403` origen no permitido ·
`404` conversación que no es de ese usuario · `422` mensaje vacío o de más de 1000 caracteres.

---

## Mantenimiento

Programar una vez al día:

```bash
# Conversaciones sin actividad desde hace más de 30 días (GLYPH_CONVERSATION_DAYS).
docker compose exec web python manage.py purge_conversations

# Auditoría con más antigüedad que la indicada (es la única forma de borrarla).
docker compose exec web python manage.py purge_audit --older-than-days 365
```

Rotar la llave de cifrado: en `GLYPH_SECRETS_KEY` poner `nueva,anterior`, correr
`manage.py reencrypt_source_passwords` y luego quitar la anterior.

---

## Desarrollo

```bash
docker compose logs -f web                       # ver el servidor
docker compose exec web python -m pytest         # pruebas
docker compose exec web ruff check .             # lint
docker compose exec web python manage.py <cmd>   # cualquier comando de Django
```

El código está montado en el contenedor: al guardar un archivo el servidor se reinicia y el
navegador se recarga solo. Solo hay que reconstruir (`docker compose up -d --build`) al cambiar
dependencias en `pyproject.toml`. En desarrollo el contenedor usa `manage.py runserver`; la
imagen arranca con uvicorn, que es lo que va a producción.

Con `GLYPH_DEBUG=true` se activan:

- **django-debug-toolbar**: pestaña a la derecha de cada página. El panel **SQL** muestra las
  consultas de la página y cuáles se repiten (un N+1). Las peticiones de htmx están en **History**.
- **django-browser-reload**: recarga el navegador al guardar una plantilla, un CSS o un `.py`.
- **django-extensions**: `manage.py shell_plus --print-sql` y `manage.py show_urls`.

### Stack

Django 6 · Django Ninja (API) · htmx y django-cotton (panel) · PostgreSQL (base propia) ·
sqlglot (validación de SQL) · SDKs de Anthropic y Google GenAI · Docker.

### Catálogo de datos

El modelo acierta más cuando sabe qué significa cada tabla, columna y código. Eso se describe en
`catalog/<fuente>/<dominio>.yaml` (formato en `core/catalog.py`) y se comprueba con
`manage.py validate_catalog`. El catálogo describe, no autoriza: lo que un rol no puede ver nunca
se le envía al modelo, esté o no en el catálogo.

### Agregar otro proveedor de modelos

Escribir un archivo en `core/llm/` que cumpla la interfaz `Provider` (`complete` y
`list_models`; ver `gemini_provider.py`) y registrarlo en `apps/llm`. El flujo no cambia.

### Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Flujo de chat (pasos, validación, ejecución) | `core/pipeline.py`, `core/sql_validation.py`, `core/execution.py` |
| Proveedores de modelos | `core/llm/` |
| API pública | `api/` |
| Panel: fuentes, clientes, permisos, auditoría, modelos, zona de pruebas | `apps/<sección>/` y `templates/panel/` |
| Conversaciones del chat | `apps/conversations/` |
| Componentes de plantillas | `templates/cotton/` |
| Estilos y scripts del panel | `static/panel/` |
| Especificaciones y tareas de cada parte | `openspec/changes/` |
| Contexto y convenciones del proyecto | `openspec/config.yaml` |

---

## Estado

Construido: núcleo de acceso (fuentes, clientes, roles, permisos por tabla y columna, validación
de SQL, ejecución en solo lectura, canje de token, auditoría), panel de configuración, perfiles
de modelos (Claude y Gemini), zona de pruebas con avance en vivo, y `POST /api/chat` con
conversaciones.

Pendiente: límite de uso por usuario, valoración de respuestas, catálogos de datos por dominio y
el set de evaluación.

---

## Licencia

Glyph se distribuye bajo la [licencia Apache 2.0](LICENSE): puedes usarlo, modificarlo y
desplegarlo en tu empresa, también con fines comerciales, siempre que conserves el aviso de
autoría ([NOTICE](NOTICE)) y la licencia. Incluye una concesión de patentes de los autores.
