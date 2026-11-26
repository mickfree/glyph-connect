# Delta for Execution

## ADDED Requirements

### Requirement: Solo se ejecuta lo validado

La ejecución DEBE recibir el resultado de la validación, no un texto SQL suelto. NO DEBE existir
ningún camino en el código que ejecute en una fuente un SQL que no pasó por la validación con el
permiso efectivo de ese mensaje.

#### Scenario: Consulta rechazada

- GIVEN una consulta que la validación rechazó
- WHEN el flujo continúa
- THEN NO DEBE abrirse ninguna conexión a la fuente por esa consulta

#### Scenario: Se ejecuta el SQL final

- GIVEN una consulta aceptada a la que la validación le añadió el tope de filas
- WHEN se ejecuta
- THEN DEBE ejecutarse el SQL final de la validación, no el que generó el modelo

### Requirement: Solo lectura

Toda conexión a una fuente DEBE abrirse en modo de solo lectura a nivel de sesión o transacción.
El usuario de base de datos de cada fuente DEBERÍA tener únicamente permiso de lectura sobre las
tablas del catálogo; Glyph NO DEBE depender de eso para su seguridad.

#### Scenario: Sesión de solo lectura

- GIVEN una fuente PostgreSQL o MySQL
- WHEN Glyph abre una conexión para consultar
- THEN la sesión DEBE quedar en solo lectura antes de ejecutar la consulta

#### Scenario: Intento de escritura que llegara a la base

- GIVEN una sentencia de escritura que por un defecto hubiera superado la validación
- WHEN se ejecuta
- THEN la base DEBE rechazarla por estar la sesión en solo lectura

### Requirement: Límite de tiempo y de filas

Cada consulta DEBE tener un tiempo máximo configurable por fuente `[PROPUESTO: 10 s por defecto]`.
Al vencer, DEBE cancelarse en la base y liberarse la conexión. El número de filas leídas NO DEBE
superar el tope de la fuente.

#### Scenario: Consulta lenta

- GIVEN una consulta que tarda más que el tiempo máximo de su fuente
- WHEN vence el plazo
- THEN DEBE cancelarse, y el usuario DEBE recibir un mensaje de que la consulta tardó demasiado

#### Scenario: Una consulta lenta no bloquea a las demás

- GIVEN varias consultas lentas simultáneas sobre la misma fuente
- WHEN se alcanza el máximo de conexiones de Glyph para esa fuente
- THEN las siguientes DEBEN esperar o fallar con un mensaje claro
- AND Glyph NO DEBE abrir más conexiones que ese máximo

### Requirement: Credenciales fuera de la base

La contraseña de una fuente DEBE leerse de la variable de entorno cuyo nombre está registrado en la
fuente. NO DEBE guardarse en la base de Glyph, ni aparecer en el admin, en la auditoría ni en los
registros de la aplicación.

#### Scenario: Variable ausente

- GIVEN una fuente cuya variable de entorno no está definida
- WHEN se intenta consultar
- THEN la consulta DEBE fallar con un mensaje que nombra la variable, sin revelar otras credenciales

#### Scenario: Error de conexión

- GIVEN un fallo al conectar con una fuente
- WHEN se registra el error
- THEN el registro NO DEBE contener la contraseña ni la cadena de conexión completa

### Requirement: Errores de la base

Un error devuelto por la base DEBE volver al flujo con su mensaje, para que el modelo pueda
corregir la consulta, con un máximo de intentos `[PROPUESTO: 2 en total]`. La consulta corregida
DEBE pasar otra vez por la validación. El usuario NO DEBE ver el mensaje de error crudo de la base.

#### Scenario: Corrección tras un error

- GIVEN una consulta aceptada que la base rechaza por una columna inexistente
- WHEN el modelo genera una versión corregida
- THEN esa versión DEBE validarse de nuevo antes de ejecutarse

#### Scenario: Se agotan los intentos

- GIVEN una consulta que sigue fallando tras el máximo de intentos
- WHEN el flujo termina
- THEN el usuario DEBE recibir un mensaje genérico de que no se pudo responder

### Requirement: Fuentes independientes

La caída o la lentitud de una fuente NO DEBE impedir las consultas a las demás.

#### Scenario: Una fuente caída

- GIVEN la fuente `extranet` inaccesible
- WHEN un usuario pregunta algo que se responde con `centro_control`
- THEN la pregunta DEBE responderse con normalidad
