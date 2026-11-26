# Delta for Config Panel

## MODIFIED Requirements

### Requirement: Fuentes

El panel DEBE permitir crear, editar y borrar fuentes, probar su conexión y registrar sus tablas y
columnas. La clave de una fuente DEBE escribirse en el panel, que la guarda cifrada. El campo de
clave DEBE ser de solo escritura: una clave guardada NO DEBE volver a mostrarse en ninguna
pantalla. El panel NO ofrece registrar una variable de entorno para la clave; una fuente que ya la
usa (configurada desde el admin) DEBE seguir funcionando.

#### Scenario: Alta de una fuente

- GIVEN el formulario de fuente con datos válidos, incluida la clave
- WHEN se guarda
- THEN la fuente DEBE quedar creada con la clave cifrada y el cambio registrado con su autor
- AND la clave NO DEBE aparecer en la respuesta ni en el registro de cambios

#### Scenario: Formulario inválido

- GIVEN un dato que no cumple el formato
- WHEN se guarda
- THEN DEBE mostrarse el error en el mismo formulario y NO DEBE crearse la fuente
- AND la clave escrita NO DEBE volver en la respuesta

#### Scenario: Fuente nueva sin clave

(Reemplaza a «La clave no es un campo».)

- GIVEN el formulario de una fuente nueva sin clave
- WHEN se guarda
- THEN DEBE rechazarse y NO DEBE crearse la fuente

#### Scenario: La clave guardada no se muestra

- GIVEN una fuente con clave guardada
- WHEN se abre su ficha, su formulario de edición o su página del admin
- THEN ninguna DEBE contener la clave, ni en claro ni cifrada
- AND DEBE indicarse que hay una clave guardada

#### Scenario: Editar sin tocar la clave

- GIVEN una fuente con clave guardada
- WHEN se guarda el formulario con el campo de clave vacío
- THEN la clave guardada DEBE conservarse

#### Scenario: Fuente con variable de entorno

- GIVEN una fuente cuya clave está en una variable de entorno
- WHEN se edita desde el panel con el campo de clave vacío
- THEN DEBE seguir usando su variable, y el formulario DEBE decir de cuál se trata

#### Scenario: Escribir la clave reemplaza la variable

- GIVEN una fuente cuya clave está en una variable de entorno
- WHEN se guarda con una clave escrita
- THEN la clave DEBE quedar cifrada y la fuente DEBE dejar de usar la variable

#### Scenario: Sin llave de cifrado

- GIVEN un entorno sin `GLYPH_SECRETS_KEY`
- WHEN se guarda una fuente con una clave escrita
- THEN DEBE rechazarse con un mensaje que nombra la llave que falta, y NO DEBE guardarse nada

#### Scenario: Probar la conexión

- GIVEN una fuente
- WHEN se prueba su conexión
- THEN DEBE indicarse si respondió, y un fallo NO DEBE mostrar la clave

#### Scenario: Registrar tablas

- GIVEN una fuente accesible
- WHEN se leen sus tablas desde el panel
- THEN DEBEN quedar registradas sus tablas y columnas
- AND ningún rol DEBE ganar acceso por ello

#### Scenario: Borrar una fuente

- GIVEN una fuente con tablas registradas, asignada a un cliente y con permisos de roles
- WHEN se borra desde el panel
- THEN DEBEN desaparecer la fuente, sus tablas y columnas y los permisos sobre ellas
- AND el cliente y sus roles DEBEN seguir existiendo, sin esa fuente
- AND el borrado DEBE quedar registrado con su autor

#### Scenario: El borrado avisa lo que se pierde

- GIVEN la ficha de una fuente
- WHEN se muestra el botón de borrar
- THEN la confirmación DEBE decir cuántas tablas y permisos se pierden y qué clientes la usan

#### Scenario: Borrar exige una acción explícita y el permiso

- GIVEN la dirección de borrar una fuente
- WHEN se abre con una petición de lectura, o la envía alguien sin permiso de borrar fuentes
- THEN la fuente NO DEBE borrarse
