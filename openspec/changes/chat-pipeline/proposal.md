# Propuesta: flujo de chat con modelos

Estado: **en construcción a pedido del usuario**. Hechos la interfaz de modelos, el catálogo, el
flujo y una zona de pruebas en el panel (ver `tasks.md`); faltan la API pública de chat, el
catálogo de Centro de Control y las evaluaciones. Los valores `[PROPUESTO]` siguen sin confirmar.

Cambios respecto del borrador, decididos al construir:

- Se agregó la capacidad `playground` (zona de pruebas en el panel), que el usuario pidió para
  probar el chat sin tocar Centro de Control. Es el primer consumidor del flujo.
- El tiempo máximo de cada llamada a un modelo es de 60 s, no 30: los modelos que escriben el SQL
  razonan antes de responder y 30 s daba poco margen. Se cambia con `GLYPH_LLM_TIMEOUT_SECONDS`.
- El perfil de modelos tiene un proveedor y un modelo por tarea (no un proveedor por tarea).
- Hay dos proveedores: Anthropic y Gemini. El segundo se adelantó porque es la clave que el
  usuario tiene hoy.
- El perfil se configura en el panel («Modelos»), no solo en el admin, y la clave de API puede
  guardarse cifrada desde ahí, igual que la de las fuentes (`source-credentials`). Esto reemplaza
  el requisito «Claves de proveedor fuera de la base»: la variable de entorno queda como
  alternativa.
- El catálogo es opcional: sin él, el modelo recibe los nombres de las tablas y columnas
  permitidas, sin descripciones. Sirve para probar; la exactitud depende de escribirlo.

Depende de `core-access-foundation` (identidad, permisos, validación de SQL, ejecución y
auditoría), que ya está construido.

## Por qué

Glyph ya sabe quién pregunta, qué puede ver, qué SQL es aceptable, cómo ejecutarlo y cómo
registrarlo. Falta lo que convierte una pregunta escrita como habla la gente en una consulta
correcta y en una respuesta: el modelo, el conocimiento del negocio que el modelo necesita, y la
ruta HTTP por la que entra el mensaje.

Las preguntas reales son coloquiales («¿dónde anda la unidad de Juan?», «los de ayer que no
llegaron»). Un modelo que solo ve nombres de tablas como `ochg_manifiesto` falla. La exactitud
depende sobre todo del catálogo (qué significa cada tabla, columna y código) y de poder medirla,
no del modelo elegido.

## Qué cambia

Se agregan cinco capacidades:

| Capacidad | Qué garantiza |
|---|---|
| `llm` | Una interfaz propia para llamar modelos, con el proveedor y el modelo configurables por cliente y por tarea |
| `catalog` | El conocimiento de negocio de cada fuente, por dominio, y que el modelo solo recibe la parte que el rol puede ver |
| `query-pipeline` | Los pasos fijos que llevan de la pregunta a la respuesta, y qué pasa cuando alguno falla |
| `chat-api` | `POST /chat`: entrada del mensaje, respuesta en streaming y conversación |
| `evals` | Un set de preguntas con respuesta esperada para medir la exactitud antes de cambiar un prompt, el catálogo o un modelo |

## Decidido por el usuario

- Sin framework de agentes ni opencode: SDK de cada proveedor detrás de una interfaz propia.
- El flujo lo conduce el código, con pasos fijos. No hay un «agente maestro» que decida qué hacer.
- El modelo es configurable por cliente: un cliente puede usar Gemini y otro Claude.
- Un modelo más económico para las tareas sencillas y uno más capaz para generar el SQL.
- El catálogo no se escribe todo a mano: se genera un borrador y una persona lo corrige.
- Piloto con Centro de Control, sobre `centro_control` y `extranet`.

## Propuesto, sin confirmar

Marcado como `[PROPUESTO]` dentro de cada spec. Lo principal:

- Perfil de modelos por defecto: Haiku 5.5 para reescribir la pregunta y redactar la respuesta,
  Sonnet 5.5 para elegir tablas y generar el SQL, Opus 5.5 solo en el reintento.
- Primer proveedor implementado: Anthropic. El segundo (Gemini) se agrega cuando un cliente lo pida;
  la interfaz se prueba desde el inicio con un proveedor falso para que agregarlo no toque el flujo.
- El catálogo se guarda como archivos YAML por dominio dentro del repositorio, no en la base:
  así cada cambio queda revisado en git y las evaluaciones corren contra una versión conocida.
- Primer dominio: operaciones de la extranet (manifiesto, programación, cita, guía de cliente).
- Las filas devueltas solo se envían a un proveedor externo si el cliente lo tiene permitido. Si no,
  la respuesta se arma sin modelo: una tabla con los datos y una frase fija.
- La conversación recuerda los últimos 6 mensajes para entender preguntas de seguimiento.
- Respuesta en streaming con Server-Sent Events.
- Límite de 20 preguntas por usuario cada 10 minutos.
- Una pregunta se responde con una sola fuente. No se cruzan datos de dos fuentes en la misma
  respuesta.

## Fuera del alcance de este cambio

- El widget de chat y el endpoint de canje dentro de Centro de Control (cambio aparte, bajo las
  reglas de ese repositorio).
- Pantallas propias del panel de configuración y la matriz de permisos (esperan el diseño base).
- Cruce de datos entre dos fuentes en una misma respuesta.
- Permiso por filas y usuarios externos (clientes de la empresa).
- Gráficos, exportación a Excel, voz y WhatsApp.
- Modelos alojados en servidores propios. La interfaz lo permite; no se implementa aún.
- Que el modelo aprenda solo de las correcciones de los usuarios.

## Preguntas abiertas

1. **¿Pueden salir filas de las fuentes a un proveedor externo?** Decide si la respuesta la redacta
   un modelo o se muestra como tabla. Hasta que se responda, el valor por omisión es que no salen.
2. **Proveedor y clave de API** para el piloto.
3. **Usuario de solo lectura** en `extranet` y en `centro_control`. Sin él no se puede generar el
   borrador del catálogo ni correr las evaluaciones contra datos reales.
4. **Preguntas reales de los operadores** (10 a 20), tal como las escribirían. Son la base del set
   de evaluación.
5. **Tablas duplicadas de la extranet** (por ejemplo `ochg_cuenta` y `ochg_ge_cuenta`): cuál es la
   vigente lo tiene que decir alguien que conozca el sistema.
6. **Exactitud mínima** para abrir el piloto a los operadores. Se propone 80 % del set de evaluación.
7. ¿Se guarda el texto de las conversaciones, y por cuánto tiempo?
