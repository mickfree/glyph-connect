# Delta for Chat API

## ADDED Requirements

### Requirement: Envío de un mensaje

`POST /api/chat` DEBE recibir el texto del mensaje y, opcionalmente, el identificador de una
conversación. DEBE exigir un token de chat válido. La identidad con la que se atiende DEBE salir
solo del token, según `identity`.

#### Scenario: Mensaje sin token

- GIVEN una petición sin token de chat
- WHEN llega a `POST /api/chat`
- THEN DEBE responder 401 y NO DEBE llamarse a ningún modelo

#### Scenario: Mensaje vacío o demasiado largo

- GIVEN un mensaje vacío o que supera el largo máximo `[PROPUESTO: 1000 caracteres]`
- WHEN llega a `POST /api/chat`
- THEN DEBE responder 422 y NO DEBE llamarse a ningún modelo

#### Scenario: Origen no permitido

- GIVEN un token válido y una petición desde un origen no registrado para ese cliente
- WHEN llega a `POST /api/chat`
- THEN DEBE responder 403

### Requirement: Respuesta en streaming

La respuesta `[PROPUESTO: Server-Sent Events]` DEBE enviarse a medida que se produce: primero
avisos del paso en curso, luego el texto de la respuesta, y al final un evento de cierre. Los avisos
de paso NO DEBEN incluir el SQL, nombres de tablas ni detalles internos.

#### Scenario: Pregunta respondida

- GIVEN una pregunta que termina con respuesta
- WHEN el cliente lee el flujo de eventos
- THEN DEBE recibir al menos un aviso de avance, el texto de la respuesta y un evento de cierre

#### Scenario: Fallo a mitad de la respuesta

- GIVEN un fallo después de haber empezado a enviar eventos
- WHEN se interrumpe el flujo
- THEN el cliente DEBE recibir un evento de error con un mensaje genérico y el flujo DEBE cerrarse

#### Scenario: El usuario cierra la ventana

- GIVEN una respuesta en curso
- WHEN el cliente corta la conexión
- THEN la pregunta DEBE quedar igualmente registrada en la auditoría

### Requirement: Datos de la respuesta

Además del texto, el cierre DEBE incluir las filas devueltas como datos (columnas y filas), para
que el cliente pueda mostrarlas en una tabla. El SQL ejecutado `[PROPUESTO]` NO DEBE enviarse al
cliente, salvo a los roles que el cliente marque para verlo.

#### Scenario: Tabla de resultados

- GIVEN una respuesta con filas
- WHEN el cliente recibe el cierre
- THEN DEBE poder dibujar una tabla solo con las columnas permitidas para ese rol

### Requirement: Conversación

Los mensajes de un usuario DEBEN poder agruparse en conversaciones. El flujo DEBE recibir los
últimos mensajes de la conversación `[PROPUESTO: 6]` para entender las preguntas de seguimiento.
Una conversación pertenece a un cliente y a un usuario; nadie más PUEDE leerla ni continuarla.

#### Scenario: Conversación de otro usuario

- GIVEN el identificador de una conversación de otro usuario del mismo cliente
- WHEN se envía un mensaje con ese identificador
- THEN DEBE responder 404, sin revelar que la conversación existe

#### Scenario: Cambia el rol del usuario

- GIVEN una conversación iniciada con un rol y un token nuevo con otro rol
- WHEN se envía un mensaje
- THEN el permiso efectivo DEBE ser el del rol del token actual
- AND los datos de respuestas anteriores NO DEBEN reenviarse al modelo

### Requirement: Lo que se guarda de una conversación

De cada conversación DEBEN guardarse las preguntas y el texto de las respuestas. Las filas
devueltas NO DEBEN guardarse, igual que en la auditoría. Las conversaciones DEBEN eliminarse
pasado un plazo `[PROPUESTO: 30 días]`.

#### Scenario: Respuesta con datos personales

- GIVEN una respuesta que mostró una tabla con nombres de conductores
- WHEN se guarda la conversación
- THEN DEBE guardarse el texto de la respuesta y NO DEBE guardarse la tabla

### Requirement: Límite de uso

Cada usuario DEBE tener un máximo de preguntas por ventana de tiempo
`[PROPUESTO: 20 cada 10 minutos]`, configurable por cliente. Un usuario NO DEBE poder tener más de
una pregunta en curso a la vez.

#### Scenario: Límite alcanzado

- GIVEN un usuario que alcanzó su máximo de preguntas en la ventana
- WHEN envía otra
- THEN DEBE responder 429 con el tiempo de espera, y NO DEBE llamarse a ningún modelo

#### Scenario: Dos preguntas a la vez

- GIVEN un usuario con una pregunta en curso
- WHEN envía otra
- THEN la segunda DEBE rechazarse con un mensaje claro

### Requirement: Valoración de la respuesta

El usuario DEBERÍA poder marcar una respuesta como correcta o incorrecta, con un comentario
opcional. La valoración DEBE quedar ligada a la pregunta de la auditoría, para alimentar el set de
evaluación.

#### Scenario: Respuesta marcada como incorrecta

- GIVEN una respuesta de una conversación propia
- WHEN el usuario la marca como incorrecta
- THEN un administrador de Glyph DEBE poder ver esa pregunta, su SQL y la valoración
