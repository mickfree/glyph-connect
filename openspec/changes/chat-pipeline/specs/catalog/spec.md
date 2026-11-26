# Delta for Catalog

## ADDED Requirements

### Requirement: Catálogo por fuente y por dominio

Cada fuente DEBE tener un catálogo dividido en dominios (por ejemplo, operaciones). De cada tabla
el catálogo DEBE poder describir: para qué sirve, qué significa cada columna, cómo se relaciona con
otras tablas, qué significa cada código de estado, con qué otros nombres la llama la gente, y
ejemplos de pregunta con su consulta correcta. El catálogo `[PROPUESTO]` se guarda en archivos YAML
dentro del repositorio.

#### Scenario: Código de estado

- GIVEN una columna de estado cuyos valores son números
- WHEN el catálogo define qué significa cada valor
- THEN el modelo DEBE recibir esos significados al generar SQL sobre esa tabla

#### Scenario: Nombre coloquial

- GIVEN una tabla que los operadores llaman de otra forma
- WHEN una pregunta usa ese nombre
- THEN el catálogo DEBE permitir encontrar la tabla correcta

### Requirement: El catálogo no concede acceso

El catálogo describe; no autoriza. Que una tabla o columna esté descrita NO DEBE hacerla visible
para ningún rol. Los permisos se definen únicamente en la configuración de permisos.

#### Scenario: Tabla descrita y no permitida

- GIVEN una tabla descrita en el catálogo y un rol sin permiso sobre ella
- WHEN un usuario con ese rol hace una pregunta
- THEN esa tabla NO DEBE formar parte de lo que recibe el modelo

### Requirement: El modelo solo recibe lo permitido

Antes de cada llamada a un modelo, el catálogo DEBE filtrarse con el permiso efectivo de ese
mensaje. Las tablas, columnas, relaciones, sinónimos y ejemplos que involucren algo no permitido
NO DEBEN enviarse.

#### Scenario: Columna no permitida

- GIVEN el rol `Operador` con `conductor(nombre, estado)` y el catálogo que describe también `telefono`
- WHEN se arma lo que recibe el modelo
- THEN la descripción de `telefono` NO DEBE estar incluida

#### Scenario: Relación hacia una tabla no permitida

- GIVEN una relación entre una tabla permitida y otra que no lo es
- WHEN se arma lo que recibe el modelo
- THEN esa relación NO DEBE estar incluida

#### Scenario: Ejemplo que usa algo no permitido

- GIVEN un ejemplo cuya consulta usa una columna que el rol no puede ver
- WHEN se arma lo que recibe el modelo
- THEN ese ejemplo NO DEBE estar incluido

#### Scenario: Rol sin permisos

- GIVEN un rol sin ninguna tabla permitida
- WHEN un usuario con ese rol hace una pregunta
- THEN NO DEBE llamarse a ningún modelo con datos del catálogo
- AND el usuario DEBE recibir un mensaje de que no tiene acceso a esa información

### Requirement: Catálogo coherente con la fuente

Al cargar el catálogo DEBE comprobarse contra las tablas y columnas registradas de la fuente. Una
tabla o columna descrita que no está registrada DEBE reportarse como error de carga, con su nombre.
Los ejemplos DEBEN pasar la validación de SQL con un permiso que incluya todo lo que usan.

#### Scenario: Columna que ya no existe

- GIVEN un catálogo que describe una columna que no está registrada en la fuente
- WHEN se valida el catálogo
- THEN la validación DEBE fallar y nombrar esa columna

#### Scenario: Ejemplo con SQL inválido

- GIVEN un ejemplo cuya consulta no es un `SELECT` válido para el motor de la fuente
- WHEN se valida el catálogo
- THEN la validación DEBE fallar y señalar ese ejemplo

#### Scenario: Catálogo inválido en producción

- GIVEN un catálogo que no pasa la validación
- WHEN arranca el servicio
- THEN las preguntas sobre esa fuente DEBEN fallar con un mensaje genérico, sin usar un catálogo a medias

### Requirement: Borrador generado, corrección humana

DEBE existir una herramienta que genere un borrador del catálogo de un dominio a partir del esquema
de la fuente y de las tablas que se le indiquen. El borrador DEBE marcar cada descripción como no
revisada. Una descripción no revisada NO DEBERÍA usarse en producción sin que una persona la
confirme.

#### Scenario: Borrador de un dominio

- GIVEN una lista de tablas de la extranet
- WHEN se genera el borrador
- THEN DEBE obtenerse un archivo con esas tablas, sus columnas y descripciones propuestas, todas
  marcadas como no revisadas

#### Scenario: Regenerar no pisa lo revisado

- GIVEN un catálogo con descripciones ya revisadas
- WHEN se vuelve a generar el borrador del mismo dominio
- THEN las descripciones revisadas NO DEBEN sobrescribirse

### Requirement: Solo lo relevante para cada pregunta

El modelo que genera el SQL NO DEBERÍA recibir el catálogo completo de la fuente, sino las tablas
elegidas para esa pregunta `[PROPUESTO: como máximo 8]`, con sus relaciones y los ejemplos más
parecidos.

#### Scenario: Fuente con cientos de tablas

- GIVEN una fuente con cientos de tablas permitidas
- WHEN se genera el SQL de una pregunta
- THEN el modelo DEBE recibir solo las tablas elegidas para esa pregunta
