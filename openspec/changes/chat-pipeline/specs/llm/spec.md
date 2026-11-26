# Delta for LLM

## ADDED Requirements

### Requirement: Interfaz propia de modelos

El flujo DEBE llamar a los modelos solo a través de una interfaz propia de Glyph (`core/llm`), que
recibe mensajes y devuelve texto o una salida estructurada, junto con los tokens consumidos. El
flujo NO DEBE importar el SDK de ningún proveedor ni depender de la forma de sus respuestas.

#### Scenario: Agregar un proveedor

- GIVEN un proveedor nuevo implementado detrás de la interfaz
- WHEN se asigna a una tarea de un cliente
- THEN el flujo DEBE funcionar sin cambios en su código

#### Scenario: Pruebas sin clave de API

- GIVEN un proveedor falso que devuelve respuestas fijas
- WHEN se corren las pruebas del flujo
- THEN DEBEN pasar sin red ni clave de API

### Requirement: Modelo por cliente y por tarea

Cada cliente DEBE tener un perfil de modelos que indica, para cada tarea del flujo (reescribir la
pregunta, elegir tablas, generar SQL, corregir SQL, redactar la respuesta), qué proveedor y qué
modelo se usa. Un cliente sin perfil propio DEBE usar el perfil por defecto de Glyph
`[PROPUESTO: Haiku 5.5 para reescribir y redactar, Sonnet 5.5 para elegir tablas y generar SQL,
Opus 5.5 para corregir]`.

#### Scenario: Dos clientes, dos proveedores

- GIVEN el cliente A con un perfil que usa un proveedor y el cliente B con otro
- WHEN un usuario de cada uno hace una pregunta
- THEN cada pregunta DEBE resolverse con los modelos del perfil de su cliente

#### Scenario: Cliente sin perfil

- GIVEN un cliente al que no se le configuró ningún perfil
- WHEN uno de sus usuarios hace una pregunta
- THEN DEBE usarse el perfil por defecto

#### Scenario: Cambio de perfil

- GIVEN un cliente al que se le cambia el modelo de una tarea en el admin
- WHEN llega la siguiente pregunta
- THEN DEBE usarse el modelo nuevo, sin reiniciar el servicio

### Requirement: Claves de proveedor fuera de la base

La clave de API de un proveedor DEBE leerse de una variable de entorno cuyo nombre está registrado
en la configuración. NO DEBE guardarse en la base de Glyph ni aparecer en el admin, en la auditoría
ni en los registros de la aplicación.

#### Scenario: Variable ausente

- GIVEN un perfil que usa un proveedor cuya variable de entorno no está definida
- WHEN llega una pregunta
- THEN el usuario DEBE recibir un mensaje genérico de que el servicio no está disponible
- AND el registro DEBE nombrar la variable que falta, sin revelar otras claves

### Requirement: Salida estructurada verificada

Cuando una tarea espera una salida con forma definida (lista de tablas, SQL), el resultado DEBE
comprobarse contra esa forma antes de usarse. Una salida que no cumple DEBE tratarse como un fallo
del paso, no pasarse al paso siguiente.

#### Scenario: El modelo devuelve otra cosa

- GIVEN la tarea de generar SQL
- WHEN el modelo responde con una explicación en vez de una consulta
- THEN el paso DEBE fallar y contar como un intento

### Requirement: Fallos del proveedor

Cada llamada DEBE tener un tiempo máximo `[PROPUESTO: 60 s]`. Un error transitorio del proveedor
(saturación, límite de uso, corte de red) DEBE reintentarse un número acotado de veces
`[PROPUESTO: 2]`. Agotados los reintentos, el usuario DEBE recibir un mensaje genérico, sin el error
crudo del proveedor.

#### Scenario: Proveedor caído

- GIVEN un proveedor que no responde
- WHEN vence el tiempo máximo y se agotan los reintentos
- THEN el usuario DEBE recibir un mensaje de que no se pudo responder en este momento
- AND la pregunta DEBE quedar en la auditoría como fallida

### Requirement: Registro de consumo

Cada llamada a un modelo DEBE registrar la tarea, el proveedor, el modelo y los tokens de entrada y
de salida, ligados a la pregunta, para atribuir el costo a cada cliente.

#### Scenario: Pregunta con varias llamadas

- GIVEN una pregunta que usó tres tareas con dos modelos distintos
- WHEN se consulta su registro
- THEN DEBEN constar las tres llamadas con su modelo y sus tokens

### Requirement: Las filas solo salen si el cliente lo permite

Cada cliente DEBE tener una marca que indica si las filas devueltas por sus fuentes pueden enviarse
a un proveedor externo de modelos `[PROPUESTO: desactivada por omisión]`. Con la marca desactivada,
ninguna llamada a un proveedor externo DEBE contener filas de una fuente.

#### Scenario: Cliente que no permite la salida de filas

- GIVEN un cliente con la marca desactivada y un proveedor externo en su perfil
- WHEN una consulta devuelve filas
- THEN la respuesta DEBE armarse sin enviar esas filas a ningún modelo externo

#### Scenario: Lo que sí se envía

- GIVEN el mismo cliente
- WHEN se genera el SQL
- THEN al proveedor DEBEN enviarse la pregunta y la parte permitida del catálogo, y NO DEBEN
  enviarse filas de ninguna tabla
