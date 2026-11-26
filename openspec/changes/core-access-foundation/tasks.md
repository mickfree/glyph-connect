# Tareas: núcleo de acceso de Glyph

Ninguna tarea empieza hasta que el usuario apruebe la propuesta y las specs.

## 1. Esqueleto del proyecto

Con `pip` + `venv` (no requiere instalar nada más; `pyproject.toml` sirve igual para `uv`).

- [x] 1.1 `pyproject.toml` con Django, Django Ninja, sqlglot, pytest y ruff
- [x] 1.2 Proyecto Django en `config/` (un solo `settings.py`, lectura de `.env` con prefijo `GLYPH_`)
- [x] 1.3 `docker-compose.yml` con el PostgreSQL propio de Glyph y `.env.example`
      (escrito; el contenedor todavía no se levantó ni se corrieron migraciones)
- [x] 1.4 Carpetas `apps/`, `core/`, `api/`, `tests/` y prueba de humo de `GET /health`

## 2. Validación de SQL (`sql-validation`)

No necesita base de datos ni clave de API.

- [x] 2.1 Tipos de entrada y salida: permiso efectivo, resultado de validación
- [x] 2.2 Pruebas de cada escenario de la spec, en rojo
- [x] 2.3 Una sola sentencia `SELECT`; rechazo de escritura, varias sentencias y SQL no analizable
- [x] 2.4 Tablas permitidas, incluidas subconsultas, `UNION`, otras bases y esquemas del sistema
- [x] 2.5 Columnas permitidas en toda la consulta; tratamiento del asterisco
- [x] 2.6 Tope de filas
- [x] 2.7 Funciones peligrosas y construcciones no soportadas por MySQL 5.7
- [x] 2.8 Motivos de rechazo

## 3. Configuración (`permissions`)

- [x] 3.1 Modelos `Client`, `DataSource`, `SourceTable`, `SourceColumn`, `Role` y
      `TablePermission` (las columnas permitidas son una relación de `TablePermission`)
- [x] 3.2 Admin de Django para esos modelos, con textos en español
- [x] 3.3 Cálculo del permiso efectivo y pruebas de cada escenario
- [x] 3.4 Vista de matriz de permisos por rol (hecha en el cambio `config-panel`)

## 4. Identidad (`identity`)

- [x] 4.1 Credencial de cliente: generación, guardado como hash, rotación
- [x] 4.2 `POST /token`: canje y emisión del token firmado
- [x] 4.3 Verificación del token en la API; identidad solo desde el token
- [x] 4.4 Orígenes permitidos por cliente
- [x] 4.5 Pruebas de cada escenario

## 5. Ejecución (`execution`)

Probada contra contenedores locales. Falta probarla contra las fuentes reales, que requieren
un usuario de solo lectura en cada una (pregunta abierta 4).

- [x] 5.1 Conexión por motor en solo lectura, con credencial desde variable de entorno
- [x] 5.2 Timeout, tope de filas y máximo de conexiones por fuente
- [x] 5.3 La ejecución solo acepta un resultado de validación
- [x] 5.4 Pruebas contra un PostgreSQL y un MySQL 5.7 locales en contenedor
- [x] 5.5 Flujo generar → validar → ejecutar con reintento (`run_query`); el modelo se conecta
      en un cambio posterior
- [x] 5.6 Comando `sync_source_schema` para registrar tablas y columnas de una fuente

## 6. Auditoría (`audit`)

- [x] 6.1 Modelos `QuestionLog`, `QueryLog` y `ModelUsage`, y escritura desde el flujo
      (`apps/audit/recorder.py`; lo llamará el flujo con modelos en el cambio siguiente)
- [x] 6.2 Registro de canjes fallidos (`TokenExchangeFailure`) y de consultas rechazadas
- [x] 6.3 Admin de solo lectura con filtros
- [x] 6.4 Pruebas de cada escenario
- [x] 6.5 Comando `purge_audit` como única vía de borrado (el plazo de retención sigue abierto)
