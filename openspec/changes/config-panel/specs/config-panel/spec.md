# Delta for Config Panel

## ADDED Requirements

### Requirement: Acceso al panel

Toda pantalla y acción del panel DEBE exigir sesión iniciada con una cuenta de personal activa.
Cada pantalla DEBE exigir además el permiso de ver su modelo, y cada acción que guarda, el permiso
de añadir, cambiar o borrar que corresponda `[PROPUESTO]`.

#### Scenario: Visitante sin sesión

- GIVEN un visitante sin sesión
- WHEN abre una pantalla del panel
- THEN DEBE ser llevado al inicio de sesión

#### Scenario: Petición parcial sin sesión

- GIVEN una sesión vencida
- WHEN el navegador pide un fragmento con htmx
- THEN la respuesta DEBE llevar la página entera al inicio de sesión, no incrustarlo en el fragmento

#### Scenario: Cuenta que no es de personal

- GIVEN una cuenta activa que no es de personal
- WHEN abre el panel
- THEN DEBE recibir un error de acceso denegado

#### Scenario: Personal sin permiso sobre el modelo

- GIVEN una cuenta de personal con permiso de ver fuentes y sin permiso de cambiarlas
- WHEN intenta guardar una fuente
- THEN DEBE recibir un error de acceso denegado y la fuente NO DEBE cambiar

### Requirement: Listados con búsqueda y paginación

Los listados DEBEN poder buscarse y DEBEN paginarse cuando superan el tamaño de página. Una
petición hecha con htmx DEBE recibir solo el fragmento del listado; una petición normal a la misma
dirección DEBE recibir la página completa. El paginador DEBE conservar la búsqueda y los filtros.

#### Scenario: Petición con htmx

- GIVEN un listado
- WHEN se pide con htmx
- THEN la respuesta DEBE ser solo el fragmento, sin el armazón de la página

#### Scenario: Búsqueda

- GIVEN varias fuentes registradas
- WHEN se busca por parte del nombre
- THEN DEBEN mostrarse solo las que coinciden

#### Scenario: Paginación

- GIVEN una fuente con más tablas que el tamaño de página
- WHEN se pide una página posterior con una búsqueda activa
- THEN DEBE mostrarse esa página de los resultados de la búsqueda

### Requirement: Fuentes

El panel DEBE permitir crear y editar fuentes, probar su conexión y registrar sus tablas y
columnas. La clave de una fuente NO DEBE poder escribirse ni verse en el panel: solo el nombre de
su variable de entorno.

#### Scenario: Alta de una fuente

- GIVEN el formulario de fuente con datos válidos
- WHEN se guarda
- THEN la fuente DEBE quedar creada y el cambio registrado con su autor

#### Scenario: Formulario inválido

- GIVEN un nombre de variable de entorno que no cumple el formato
- WHEN se guarda
- THEN DEBE mostrarse el error en el mismo formulario y NO DEBE crearse la fuente

#### Scenario: La clave no es un campo

- GIVEN el formulario de una fuente
- WHEN se muestra
- THEN NO DEBE contener ningún campo para la clave

#### Scenario: Probar la conexión

- GIVEN una fuente
- WHEN se prueba su conexión
- THEN DEBE indicarse si respondió, y un fallo NO DEBE mostrar la clave

#### Scenario: Registrar tablas

- GIVEN una fuente accesible
- WHEN se leen sus tablas desde el panel
- THEN DEBEN quedar registradas sus tablas y columnas
- AND ningún rol DEBE ganar acceso por ello

### Requirement: Clientes, credencial y roles

El panel DEBE permitir crear y editar clientes, asignarles fuentes y orígenes, generar su
credencial y administrar sus roles. Un origen DEBE ser exacto: esquema, servidor y puerto, sin ruta
ni comodines.

#### Scenario: Origen inválido

- GIVEN un origen sin esquema, con ruta o con comodín
- WHEN se guarda el cliente
- THEN DEBE rechazarse con un mensaje que lo señale

#### Scenario: La credencial se muestra una vez

- GIVEN un cliente
- WHEN se genera su credencial
- THEN el valor DEBE mostrarse en esa respuesta y en ninguna otra pantalla después
- AND NO DEBE quedar en el registro de cambios
- AND la credencial anterior DEBE dejar de funcionar

#### Scenario: Generar exige una acción explícita

- GIVEN un cliente con credencial
- WHEN se abre la dirección de generar con una petición de lectura
- THEN la credencial NO DEBE cambiar

#### Scenario: Alta y baja de un rol

- GIVEN un cliente
- WHEN se agrega un rol con un nombre ya registrado para ese cliente
- THEN DEBE rechazarse
- AND al borrar un rol, sus permisos DEBEN desaparecer con él

### Requirement: Matriz de permisos por rol

Para cada rol, el panel DEBE mostrar las tablas de las fuentes asignadas a su cliente con el acceso
que tiene sobre cada una, y permitir cambiarlo a: sin acceso, columnas elegidas o todas las
columnas. Lo que no se marca queda denegado.

#### Scenario: Denegado por defecto

- GIVEN un rol recién creado
- WHEN se abre su matriz
- THEN todas las tablas DEBEN aparecer sin acceso

#### Scenario: Columnas elegidas

- GIVEN una tabla con tres columnas
- WHEN se marcan dos y se guarda
- THEN el permiso efectivo del rol DEBE incluir solo esas dos

#### Scenario: Todas las columnas

- GIVEN una tabla marcada con todas las columnas
- WHEN la tabla gana una columna nueva
- THEN el permiso efectivo DEBE incluirla

#### Scenario: Quitar el acceso

- GIVEN una tabla con acceso
- WHEN se guarda «sin acceso», o «columnas elegidas» sin ninguna marcada
- THEN la tabla DEBE dejar de estar en el permiso efectivo

#### Scenario: Columnas de otra tabla

- GIVEN un envío que incluye columnas de otra tabla
- WHEN se guarda
- THEN esas columnas DEBEN ignorarse

#### Scenario: Fuente no asignada al cliente

- GIVEN una tabla de una fuente que el cliente no tiene asignada
- WHEN se intenta darle permiso a un rol de ese cliente
- THEN DEBE rechazarse y la tabla NO DEBE aparecer en la matriz

### Requirement: Auditoría de solo consulta

El panel DEBE permitir consultar las preguntas y los canjes fallidos, con filtros por resultado,
cliente, rol, fuente, usuario y rango de fechas, y ver de cada pregunta sus consultas. NO DEBE
ofrecer ninguna acción que cree, modifique o borre registros de auditoría.

#### Scenario: Rechazos de un usuario

- GIVEN preguntas de varios usuarios
- WHEN se filtra por un usuario y por resultado «rechazada»
- THEN DEBEN verse solo los rechazos de ese usuario

#### Scenario: Detalle de una pregunta

- GIVEN una pregunta con una consulta rechazada
- WHEN se abre su detalle
- THEN DEBEN verse el SQL rechazado y el motivo

#### Scenario: Sin acciones de cambio

- GIVEN las pantallas de auditoría
- WHEN se les envía una petición de escritura o de borrado
- THEN ningún registro DEBE cambiar

### Requirement: Rastro de los cambios de configuración

Todo cambio hecho desde el panel (fuentes, clientes, roles, permisos, credencial) DEBE quedar
registrado con su autor y su fecha `[PROPUESTO: en el registro de cambios de Django]`.

#### Scenario: Cambio de un permiso

- GIVEN un administrador que cambia el permiso de una tabla
- WHEN se guarda
- THEN DEBE existir un registro con su usuario, el rol, la tabla y el acceso resultante
