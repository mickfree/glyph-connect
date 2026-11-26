# Delta for SQL Validation

La validación es la barrera que no depende de que el modelo se comporte bien. Recibe el SQL
generado, el dialecto de la fuente y el permiso efectivo, y devuelve si se acepta, el SQL final a
ejecutar y, si se rechaza, el motivo.

## ADDED Requirements

### Requirement: Validación sin efectos

La validación DEBE ser una función pura: NO DEBE conectarse a ninguna base ni a la red, y con las
mismas entradas DEBE dar siempre el mismo resultado.

#### Scenario: Se valida sin fuente disponible

- GIVEN una fuente que no está accesible
- WHEN se valida una consulta para esa fuente
- THEN la validación DEBE dar su resultado igualmente

### Requirement: Solo una sentencia SELECT

Solo DEBE aceptarse una única sentencia de lectura. DEBE rechazarse cualquier sentencia que
modifique datos o estructura, que cambie la sesión, o que no se pueda analizar en el dialecto de la
fuente.

#### Scenario: Sentencia de escritura

- GIVEN el SQL `DELETE FROM viaje WHERE id = 1`
- WHEN se valida
- THEN DEBE rechazarse

#### Scenario: Varias sentencias

- GIVEN el SQL `SELECT 1; DROP TABLE viaje`
- WHEN se valida
- THEN DEBE rechazarse entero

#### Scenario: Lectura que escribe

- GIVEN un `SELECT … INTO OUTFILE`, un `SELECT … INTO tabla` o un `SELECT … FOR UPDATE`
- WHEN se valida
- THEN DEBE rechazarse

#### Scenario: SQL que no se puede analizar

- GIVEN un texto que no es SQL válido en el dialecto de la fuente
- WHEN se valida
- THEN DEBE rechazarse, sin intentar ejecutarlo «por si acaso»

### Requirement: Solo tablas permitidas

Toda tabla referida en cualquier parte de la consulta DEBE estar en el permiso efectivo: en `FROM`,
en `JOIN`, en subconsultas, en expresiones de tabla comunes y en cada rama de un `UNION`.

#### Scenario: Tabla no permitida en una subconsulta

- GIVEN un rol sin acceso a `ochg_pl_planilladetalle`
- WHEN la consulta la usa dentro de una subconsulta en el `WHERE`
- THEN DEBE rechazarse

#### Scenario: Otra base del mismo servidor

- GIVEN una consulta que refiere `otra_base.tabla`
- WHEN se valida
- THEN DEBE rechazarse, aunque el usuario de la base tuviera permiso sobre ella

#### Scenario: Esquemas del sistema

- GIVEN una consulta sobre `information_schema`, `mysql`, `pg_catalog` u otro esquema del sistema
- WHEN se valida
- THEN DEBE rechazarse

### Requirement: Solo columnas permitidas

Toda columna usada DEBE estar permitida para el rol, sin importar dónde aparezca: en la lista de
selección, en `WHERE`, `JOIN`, `GROUP BY`, `HAVING` u `ORDER BY`. Filtrar u ordenar por una columna
prohibida permite deducir su contenido, así que cuenta como leerla.

#### Scenario: Columna prohibida en la selección

- GIVEN un rol con `conductor(nombre, estado)`
- WHEN la consulta selecciona `conductor.telefono`
- THEN DEBE rechazarse, nombrando la columna en el motivo

#### Scenario: Columna prohibida en el filtro

- GIVEN el mismo rol
- WHEN la consulta es `SELECT nombre FROM conductor WHERE telefono LIKE '9%'`
- THEN DEBE rechazarse

#### Scenario: Asterisco

- GIVEN un rol con `conductor(nombre, estado)`
- WHEN la consulta es `SELECT * FROM conductor`
- THEN el resultado NO DEBE incluir columnas fuera de `nombre` y `estado`
- AND `[PROPUESTO]` el asterisco se expande a las columnas permitidas en vez de rechazarse

#### Scenario: Columna sin tabla, ambigua

- GIVEN una consulta con dos tablas y una columna sin calificar que no se puede atribuir a una sola
- WHEN se valida
- THEN DEBE rechazarse

### Requirement: Tope de filas

Toda consulta aceptada DEBE salir con un límite de filas no mayor que el tope de la fuente
`[PROPUESTO: 200 por defecto]`.

#### Scenario: Consulta sin límite

- GIVEN una consulta aceptable sin `LIMIT`
- WHEN se valida
- THEN el SQL final DEBE llevar el tope de la fuente

#### Scenario: Límite mayor que el tope

- GIVEN una consulta con `LIMIT 100000`
- WHEN se valida
- THEN el SQL final DEBE llevar el tope de la fuente

#### Scenario: Límite menor que el tope

- GIVEN una consulta con `LIMIT 10`
- WHEN se valida
- THEN el SQL final DEBE conservar `LIMIT 10`

### Requirement: Funciones peligrosas

DEBEN rechazarse las funciones que leen archivos, abren conexiones, retrasan la ejecución o exponen
datos del servidor `[PROPUESTO: lista inicial LOAD_FILE, SLEEP, BENCHMARK, pg_read_file, pg_sleep,
dblink, y las variables de sistema]`.

#### Scenario: Función de retraso

- GIVEN el SQL `SELECT SLEEP(30)`
- WHEN se valida
- THEN DEBE rechazarse

### Requirement: Dialecto de la fuente

La consulta DEBE analizarse y emitirse en el dialecto de su fuente. Una construcción que la versión
de la fuente no soporta DEBERÍA rechazarse en la validación en vez de fallar al ejecutar.

#### Scenario: Función de ventana en MySQL 5.7

- GIVEN una fuente MySQL 5.7
- WHEN la consulta usa `ROW_NUMBER() OVER (…)` o una expresión de tabla común
- THEN DEBERÍA rechazarse con un motivo que el modelo pueda usar para corregir

### Requirement: Resultado explicado

El resultado DEBE indicar si la consulta se acepta, el SQL final y, en caso de rechazo, un motivo
legible que identifique la regla incumplida. El motivo NO DEBE revelar nombres de tablas o columnas
que el rol no puede ver, más allá de las que la propia consulta ya nombró.

#### Scenario: Motivo de rechazo

- GIVEN una consulta rechazada por una columna no permitida
- WHEN se devuelve el resultado
- THEN DEBE incluir la regla incumplida y la columna que la consulta intentó usar
