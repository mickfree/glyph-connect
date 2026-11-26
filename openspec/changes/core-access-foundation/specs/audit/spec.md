# Delta for Audit

## ADDED Requirements

### Requirement: Registro de cada pregunta

Por cada mensaje de un usuario, Glyph DEBE registrar: cliente, usuario, rol, fecha y hora, la
pregunta original, la fuente consultada, el SQL generado, el SQL final ejecutado, el resultado de la
validación, el número de filas devueltas y la duración.

#### Scenario: Pregunta respondida

- GIVEN una pregunta que termina en una consulta ejecutada
- WHEN el flujo concluye
- THEN DEBE existir un registro con todos los campos anteriores

#### Scenario: Pregunta con reintento

- GIVEN una pregunta cuya primera consulta falló y la segunda funcionó
- WHEN el flujo concluye
- THEN DEBEN quedar registradas las dos consultas, en orden, ligadas a la misma pregunta

### Requirement: Registro de lo denegado

Los intentos rechazados DEBEN registrarse con el mismo detalle que los aceptados, incluido el motivo:
canje de token fallido, consulta rechazada por la validación y pregunta sin permiso suficiente.

#### Scenario: Consulta rechazada

- GIVEN una consulta rechazada por usar una columna no permitida
- WHEN se registra
- THEN el registro DEBE incluir el SQL rechazado y el motivo

#### Scenario: Canje fallido

- GIVEN un intento de canje con credencial inválida
- WHEN se registra
- THEN DEBE constar el origen de la petición y la hora, sin guardar la credencial enviada

### Requirement: No se guardan los datos devueltos

La auditoría `[PROPUESTO]` DEBE guardar cuántas filas devolvió cada consulta, y NO DEBE guardar las
filas. Así el registro no se convierte en una copia de los datos de las fuentes.

#### Scenario: Consulta con datos personales

- GIVEN una consulta que devuelve nombres de conductores
- WHEN se registra
- THEN el registro DEBE contener el SQL y el número de filas, y NO DEBE contener los nombres

### Requirement: Registro de solo adición

Los registros de auditoría NO DEBEN poder modificarse ni borrarse desde el admin ni desde la API.
La eliminación por antigüedad DEBE hacerse solo mediante la política de retención.

#### Scenario: Edición desde el admin

- GIVEN un administrador de Glyph en la pantalla de auditoría
- WHEN intenta editar o borrar un registro
- THEN el admin NO DEBE ofrecer esa acción

### Requirement: Consumo de modelos

Por cada pregunta DEBERÍA registrarse qué modelo se usó en cada paso y cuántos tokens consumió, para
poder atribuir el costo a cada cliente.

#### Scenario: Costo por cliente

- GIVEN las preguntas de un mes
- WHEN se agrupan por cliente
- THEN DEBE poder obtenerse el consumo de tokens de cada uno

### Requirement: Consulta de la auditoría

El admin DEBE permitir filtrar la auditoría por cliente, usuario, rol, fuente, resultado y rango de
fechas.

#### Scenario: Rechazos de un usuario

- GIVEN un administrador de Glyph
- WHEN filtra por un usuario y por resultado «rechazada»
- THEN DEBE ver solo los intentos rechazados de ese usuario
