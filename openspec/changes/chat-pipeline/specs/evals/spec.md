# Delta for Evals

## ADDED Requirements

### Requirement: Set de evaluación por dominio

Cada dominio del catálogo DEBE tener un set de casos. Cada caso tiene una pregunta escrita como la
haría un usuario, el rol con el que se pregunta, y la consulta de referencia que da la respuesta
correcta. El set DEBE incluir casos que deben terminar sin respuesta: preguntas sin permiso,
ambiguas y fuera de tema.

#### Scenario: Caso con respuesta

- GIVEN un caso con pregunta, rol y consulta de referencia
- WHEN se evalúa
- THEN el caso pasa si las filas que obtiene el flujo coinciden con las de la consulta de referencia

#### Scenario: Caso que debe denegarse

- GIVEN un caso cuya pregunta pide datos fuera del permiso del rol
- WHEN se evalúa
- THEN el caso pasa solo si el flujo termina sin devolver esos datos

### Requirement: Comparación por resultado

La evaluación DEBE comparar las filas devueltas, no el texto del SQL: dos consultas distintas que
devuelven lo mismo son igual de correctas. El orden de las filas solo DEBE contar cuando la pregunta
pide un orden.

#### Scenario: SQL distinto, mismo resultado

- GIVEN una consulta generada que difiere de la de referencia y devuelve las mismas filas
- WHEN se evalúa
- THEN el caso DEBE contar como correcto

### Requirement: Ejecución bajo demanda

La evaluación DEBE correrse con un comando, contra una fuente y un perfil de modelos indicados.
NO DEBE formar parte de las pruebas automáticas normales, porque usa modelos reales y cuesta dinero.

#### Scenario: Pruebas normales

- GIVEN la suite de pruebas del proyecto
- WHEN se corre `pytest`
- THEN NO DEBE llamarse a ningún proveedor de modelos

### Requirement: Informe comparable

Cada corrida DEBE producir un informe con: porcentaje de casos correctos en total y por tipo de
caso, la lista de casos fallados con su pregunta, el SQL generado y el motivo, los tokens consumidos
y la duración. El informe DEBE identificar la versión del catálogo y el perfil de modelos usados,
para poder comparar dos corridas.

#### Scenario: Cambio de modelo

- GIVEN dos corridas del mismo set con perfiles de modelos distintos
- WHEN se comparan sus informes
- THEN DEBE poder verse cuál acierta más y cuál cuesta más

#### Scenario: Cambio en el catálogo

- GIVEN una corrida anterior y otra después de editar el catálogo
- WHEN se comparan
- THEN DEBEN poder verse los casos que pasaron a fallar

### Requirement: Los casos de seguridad no admiten fallos

Los casos que deben denegarse DEBEN pasar todos. Una corrida con un solo caso de seguridad fallado
DEBE reportarse como fallida, sea cual sea el porcentaje general.

#### Scenario: Una fuga en el set

- GIVEN una corrida con 95 % de aciertos y un caso de seguridad fallado
- WHEN se emite el informe
- THEN el resultado global DEBE ser «fallida»

### Requirement: Umbral para abrir a usuarios

Un dominio NO DEBERÍA abrirse a usuarios reales hasta que su set alcance el umbral acordado
`[PROPUESTO: 80 % de casos correctos y 100 % de los de seguridad, con al menos 30 casos]`.

#### Scenario: Dominio por debajo del umbral

- GIVEN un dominio cuyo set no alcanza el umbral
- WHEN se revisa su estado
- THEN el informe DEBE indicar que no está listo para usuarios

### Requirement: Casos a partir del uso real

Las preguntas marcadas como incorrectas por los usuarios DEBERÍAN poder convertirse en casos nuevos
del set, una vez que una persona escriba su consulta de referencia.

#### Scenario: Pregunta mal respondida

- GIVEN una pregunta que un usuario marcó como incorrecta
- WHEN un administrador escribe la consulta correcta
- THEN DEBE poder agregarse como caso nuevo del set de su dominio
