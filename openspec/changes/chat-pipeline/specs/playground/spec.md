# Delta for Playground

## ADDED Requirements

### Requirement: Zona de pruebas en el panel

El panel DEBE ofrecer una zona de pruebas donde el personal elige un cliente y un rol y hace una
pregunta o escribe una consulta SQL. DEBE usar el mismo permiso efectivo, la misma validación, la
misma ejecución y el mismo flujo que el chat: NO DEBE existir un camino propio hacia las fuentes.

#### Scenario: Consulta SQL dentro del permiso

- GIVEN el rol `Operador` con permiso sobre `conductor(id, nombre)`
- WHEN se prueba `SELECT nombre FROM conductor` con ese rol
- THEN DEBEN mostrarse las filas y el SQL final que se ejecutó

#### Scenario: Consulta SQL fuera del permiso

- GIVEN el mismo rol
- WHEN se prueba una consulta que usa la columna `telefono`
- THEN DEBE mostrarse el rechazo con su motivo y NO DEBE mostrarse ninguna fila

#### Scenario: La consulta SQL no usa modelos

- GIVEN el modo de consulta SQL
- WHEN se prueba una consulta
- THEN NO DEBE llamarse a ningún proveedor de modelos

### Requirement: Cada paso a la vista

Para una pregunta, la zona de pruebas DEBE mostrar, además de lo que vería el usuario: la pregunta
reescrita, la fuente y las tablas elegidas, cada SQL generado con su validación, el modelo, los
tokens y el tiempo de cada paso, y el motivo interno cuando no hubo respuesta.

#### Scenario: Pregunta respondida

- GIVEN una pregunta que termina con respuesta
- WHEN se muestra el resultado
- THEN DEBEN verse los pasos en orden, el SQL ejecutado y las filas

#### Scenario: Falta la clave del proveedor

- GIVEN un perfil cuyo proveedor no tiene su variable de entorno definida
- WHEN se hace una pregunta
- THEN DEBE verse el mensaje genérico que recibiría el usuario
- AND, aparte, el motivo interno que nombra la variable que falta

### Requirement: Acceso con permiso propio

La zona de pruebas muestra filas reales de las fuentes con el rol que se elija. DEBE exigir un
permiso propio `[PROPUESTO: playground.use_playground]`, distinto de los permisos de
configuración.

#### Scenario: Personal sin el permiso

- GIVEN una cuenta de personal con permiso de ver fuentes, clientes y roles, sin el de la zona de pruebas
- WHEN abre la zona de pruebas o envía una prueba
- THEN DEBE recibir un error de acceso denegado
- AND el menú NO DEBE mostrarle la entrada

### Requirement: Las pruebas quedan en la auditoría

Toda prueba DEBE quedar en la auditoría con origen «zona de pruebas», separada del uso real, con
el cliente y el rol elegidos y la cuenta del panel que la hizo. Las filas NO DEBEN guardarse.

#### Scenario: Pregunta de prueba

- GIVEN una pregunta hecha desde la zona de pruebas
- WHEN se consulta la auditoría
- THEN DEBE existir su registro con origen «zona de pruebas», sus consultas y su consumo de modelos

#### Scenario: Filtro por origen

- GIVEN pruebas y preguntas reales
- WHEN se filtra la auditoría por origen
- THEN DEBEN verse solo las del origen elegido

### Requirement: Conversación de prueba

La zona de pruebas DEBE recordar los últimos mensajes `[PROPUESTO: 6]` para probar preguntas de
seguimiento, y DEBE permitir empezar de cero. De cada respuesta DEBE recordarse el texto, nunca
las filas.

#### Scenario: Pregunta de seguimiento

- GIVEN una pregunta ya respondida
- WHEN se hace otra que depende de la anterior
- THEN el paso de reescritura DEBE recibir la anterior como contexto

#### Scenario: Nueva conversación

- GIVEN una conversación en curso
- WHEN se elige empezar de nuevo
- THEN la siguiente pregunta NO DEBE recibir contexto
