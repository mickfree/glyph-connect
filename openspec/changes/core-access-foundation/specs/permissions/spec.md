# Delta for Permissions

## ADDED Requirements

### Requirement: Denegado por defecto

Todo acceso que no esté concedido de forma explícita DEBE considerarse denegado. Una fuente, tabla
o columna recién registrada NO DEBE ser visible para ningún cliente ni rol hasta que se asigne.

#### Scenario: Fuente nueva

- GIVEN una fuente recién registrada, sin asignar a ningún cliente
- WHEN cualquier usuario de cualquier cliente hace una pregunta
- THEN esa fuente NO DEBE formar parte de sus permisos

#### Scenario: Rol sin permisos

- GIVEN un rol registrado al que no se le marcó ninguna tabla
- WHEN un usuario con ese rol hace una pregunta
- THEN su permiso efectivo DEBE estar vacío

### Requirement: Fuentes permitidas por cliente

Cada cliente DEBE tener una lista explícita de fuentes que puede usar, asignada a mano en el admin.
Ningún rol de un cliente PUEDE acceder a una fuente que el cliente no tiene asignada.

#### Scenario: Fuente no asignada al cliente

- GIVEN el cliente Centro de Control con las fuentes `centro_control` y `extranet`, sin `alison`
- WHEN se calcula el permiso de cualquiera de sus roles
- THEN ninguna tabla de `alison` DEBE aparecer en el permiso efectivo

#### Scenario: Se retira una fuente al cliente

- GIVEN un rol con tablas permitidas en `extranet`
- WHEN se desasigna `extranet` del cliente
- THEN esas tablas DEBEN dejar de estar en el permiso efectivo, aunque sigan marcadas en el rol

### Requirement: Tablas y columnas permitidas por rol

Para cada rol de un cliente DEBE poder marcarse qué tablas de cada fuente puede leer y, dentro de
cada tabla, qué columnas. Una tabla permitida sin lista de columnas DEBE interpretarse según lo que
se haya marcado de forma explícita: «todas» es una opción que se elige, no el valor por omisión.

#### Scenario: Columnas restringidas

- GIVEN el rol `Operador` con la tabla `conductor` y las columnas `nombre` y `estado`
- WHEN se calcula su permiso efectivo
- THEN `conductor` DEBE aparecer solo con `nombre` y `estado`

#### Scenario: Dos roles, misma tabla

- GIVEN `Operador` con `conductor(nombre, estado)` y `Administrador` con todas las columnas
- WHEN se calcula el permiso de cada uno
- THEN cada rol DEBE obtener su propia lista de columnas

#### Scenario: Columna nueva en una tabla ya permitida

- GIVEN un rol con una lista explícita de columnas sobre una tabla
- WHEN la tabla gana una columna nueva en la fuente
- THEN la columna nueva NO DEBE estar permitida hasta que se marque

### Requirement: Los roles pertenecen a un cliente

El nombre de un rol DEBE estar ligado al cliente que lo envía. Dos clientes PUEDEN tener roles con
el mismo nombre y permisos distintos.

#### Scenario: Mismo nombre, distinto cliente

- GIVEN el rol `Administrador` en Centro de Control y otro rol `Administrador` en un segundo cliente
- WHEN llega un mensaje con el token del segundo cliente y rol `Administrador`
- THEN DEBEN aplicarse los permisos del rol de ese segundo cliente

### Requirement: Permiso efectivo

El permiso efectivo de un mensaje DEBE ser la intersección entre las fuentes del cliente y las
tablas y columnas del rol. Es el único dato de acceso que reciben el flujo de consulta, la
validación de SQL y la ejecución.

#### Scenario: El modelo solo ve el permiso efectivo

- GIVEN un rol sin acceso a `riesgo_viaje_dia`
- WHEN se arma el esquema que se le muestra al modelo
- THEN `riesgo_viaje_dia` NO DEBE aparecer, ni su nombre ni sus columnas

### Requirement: Los cambios aplican de inmediato y quedan registrados

Un cambio de permisos en el admin DEBE aplicarse a la siguiente pregunta, sin reiniciar el servicio.
Todo cambio DEBE quedar registrado con quién lo hizo, cuándo y qué cambió.

#### Scenario: Se quita una columna

- GIVEN un rol con acceso a `conductor.telefono`
- WHEN un administrador de Glyph desmarca esa columna
- THEN la siguiente pregunta de un usuario con ese rol NO DEBE poder leerla
- AND el cambio DEBE figurar en el historial del admin
