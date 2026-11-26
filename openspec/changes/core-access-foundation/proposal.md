# Propuesta: núcleo de acceso de Glyph

Estado: **borrador, pendiente de revisión del usuario**.

## Por qué

Glyph va a ejecutar SQL generado por un modelo contra bases reales de la empresa. Antes de
conectar ningún modelo, tiene que existir y estar probado todo lo que impide que una pregunta
devuelva datos que no corresponden: quién pregunta, qué puede ver, qué consulta es aceptable,
cómo se ejecuta y qué queda registrado.

Estas cinco capacidades son reglas estables y verificables, así que se especifican primero y cada
escenario se convierte en una prueba. Lo que todavía es experimental (prompts, catálogo, elección
de modelos) queda fuera y se medirá con un set de evaluación.

## Qué cambia

Se agregan cinco capacidades:

| Capacidad | Qué garantiza |
|---|---|
| `identity` | Cada mensaje llega con un cliente, un usuario y un rol que no se pueden falsificar desde el chat |
| `permissions` | Qué fuentes, tablas y columnas ve cada rol de cada cliente; denegado por defecto |
| `sql-validation` | Solo se acepta un `SELECT` sobre tablas y columnas permitidas, con tope de filas |
| `execution` | Toda consulta corre en solo lectura, con timeout y tope de filas |
| `audit` | Cada pregunta, consulta y rechazo queda registrado |

## Decidido por el usuario

- Un solo servicio para todos los sistemas, no un bot por sistema.
- Las fuentes que puede usar cada cliente se marcan a mano. Centro de Control: `centro_control`
  y `extranet`, sin `alison`.
- Los usuarios y sus roles viven en la base de cada sistema cliente; Glyph solo conoce el nombre
  del rol.
- El permiso se da sobre tablas (no hace falta crear vistas), con lista de columnas.
- Autenticación propia por ahora; la adopción del Auth Service de Hagemsa queda para después.
- Python, Django + Ninja, un solo `settings.py`, identificadores en inglés y comentarios en español.
- Piloto con Centro de Control.

## Propuesto, sin confirmar

Marcado como `[PROPUESTO]` dentro de cada spec. Lo principal:

- Duración del token de chat: 15 minutos.
- `SELECT *` se expande a las columnas permitidas en vez de rechazarse.
- Tope de filas por defecto: 200. Timeout por defecto: 10 s.
- La auditoría guarda el número de filas devueltas, no las filas.
- Un rol que el cliente envía y que no está registrado hace fallar el canje de token.

## Fuera del alcance de este cambio

- El flujo con modelos (reescritura, generación de SQL, redacción) y la capa `core/llm`.
- El catálogo (descripciones, relaciones, sinónimos, ejemplos).
- El widget de chat y la integración con Centro de Control.
- Permiso por filas, usuarios externos, escritura en las fuentes, WhatsApp.
- Aceptar tokens del Auth Service (JWKS). El verificador se diseña para poder agregarlo.

## Preguntas abiertas

1. ¿Pueden salir datos de la flota a un proveedor externo de modelos, o la redacción de la
   respuesta debe hacerse con un modelo local? No bloquea este cambio.
2. Gestor de dependencias: se arrancó con `pip` + `venv`, por no requerir instalación. Falta que
   el usuario confirme si se queda así o se pasa a `uv`.
3. ¿Cuánto tiempo se conserva la auditoría?
4. Usuario de solo lectura en cada fuente: hay que crearlo. El usuario `hagemrzh_test` de la
   extranet tiene todos los privilegios sobre nueve bases, incluida una de producción, y no
   debe usarse para Glyph.
