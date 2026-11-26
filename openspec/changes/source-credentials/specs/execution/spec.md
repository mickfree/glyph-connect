# Delta for Execution

## MODIFIED Requirements

### Requirement: Credenciales de las fuentes

(Antes: «Credenciales fuera de la base».)

La contraseña de una fuente DEBE obtenerse de una de dos formas: de la variable de entorno cuyo
nombre está registrado en la fuente, o de un valor guardado **cifrado** en la base de Glyph. La
llave de cifrado DEBE leerse del entorno y NO DEBE guardarse en la base. La contraseña en claro
NO DEBE guardarse en la base, ni aparecer en el panel, en el admin, en la auditoría, en el registro
de cambios ni en los registros de la aplicación.

#### Scenario: Variable ausente

- GIVEN una fuente cuya variable de entorno no está definida
- WHEN se intenta consultar
- THEN la consulta DEBE fallar con un mensaje que nombra la variable, sin revelar otras credenciales

#### Scenario: Error de conexión

- GIVEN una fuente con una contraseña incorrecta o un servidor que no responde
- WHEN se intenta consultar
- THEN el error, el registro y el mensaje al usuario NO DEBEN contener la contraseña

#### Scenario: Clave guardada cifrada

- GIVEN una fuente con la clave guardada desde el panel
- WHEN se lee su fila en la base de Glyph
- THEN el valor guardado NO DEBE contener la clave en claro
- AND la fuente DEBE poder consultarse sin ninguna variable de entorno propia

#### Scenario: Fuente sin clave

- GIVEN una fuente sin clave guardada y sin variable de entorno registrada
- WHEN se intenta consultar
- THEN la consulta DEBE fallar con un mensaje que lo indique, sin abrir conexión

#### Scenario: Llave ausente o distinta

- GIVEN una fuente con clave guardada y un entorno sin la llave con la que se cifró
- WHEN se intenta consultar
- THEN la consulta DEBE fallar con un mensaje que nombra la llave que falta
- AND NO DEBE abrirse ninguna conexión ni mostrarse el valor cifrado

#### Scenario: Rotación de la llave

- GIVEN una clave cifrada con una llave anterior `[PROPUESTO: la llave nueva va primero en GLYPH_SECRETS_KEY y la anterior después]`
- WHEN se consulta la fuente
- THEN DEBE descifrarse con la llave anterior
- AND al volver a cifrar las claves, DEBEN quedar legibles solo con la llave nueva

#### Scenario: La clave no aparece al mostrar la conexión

- GIVEN los datos de conexión de una fuente con clave guardada
- WHEN se convierten a texto para un registro o un error
- THEN ese texto NO DEBE contener la clave
