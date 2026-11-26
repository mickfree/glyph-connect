# Delta for Panel Login

## ADDED Requirements

### Requirement: Ingreso con cuenta propia

El panel DEBE tener una pantalla de ingreso en la que una persona entra con su usuario o su correo
`[PROPUESTO]` y su contraseña. Un ingreso fallido NO DEBE revelar si la cuenta existe.

#### Scenario: Ingreso correcto

- GIVEN una cuenta activa con acceso al panel
- WHEN ingresa con su usuario o su correo y su contraseña
- THEN DEBE quedar con sesión iniciada y llegar al panel

#### Scenario: Contraseña incorrecta

- GIVEN una cuenta existente
- WHEN ingresa con una contraseña incorrecta
- THEN NO DEBE iniciarse sesión
- AND el mensaje DEBE ser el mismo que para una cuenta que no existe

#### Scenario: Cuenta desactivada

- GIVEN una cuenta desactivada
- WHEN ingresa con su contraseña correcta
- THEN NO DEBE obtener acceso al panel

### Requirement: El panel exige sesión

Ninguna pantalla del panel DEBE verse sin sesión iniciada. Una persona con sesión pero sin permiso
de acceso al panel NO DEBE poder entrar. El ingreso DEBE hacerse solo por la pantalla de ingreso:
el admin NO DEBE aceptar credenciales por otro formulario.

#### Scenario: Visitante sin sesión

- GIVEN un visitante sin sesión
- WHEN abre cualquier dirección del panel
- THEN DEBE ser llevado a la pantalla de ingreso

#### Scenario: Cuenta sin acceso al panel

- GIVEN una cuenta activa que no es de personal
- WHEN ingresa y abre el panel
- THEN DEBE recibir un error de acceso denegado

#### Scenario: Regreso a la página pedida

- GIVEN un visitante que abrió una pantalla del panel sin sesión
- WHEN ingresa
- THEN DEBE volver a esa pantalla, y nunca a una dirección de otro sitio

### Requirement: Sin registro público

Nadie DEBE poder crear su propia cuenta `[PROPUESTO]`. Las cuentas las crea un administrador.

#### Scenario: Intento de registro

- GIVEN un visitante
- WHEN envía el formulario de registro
- THEN NO DEBE crearse ninguna cuenta

### Requirement: Límite de intentos

Los ingresos fallidos sobre una misma cuenta DEBEN limitarse
`[PROPUESTO: 5 cada 5 minutos]`. Alcanzado el límite, DEBE rechazarse incluso la contraseña
correcta hasta que pase el plazo. El bloqueo de una cuenta NO DEBE afectar a las demás.

#### Scenario: Demasiados intentos

- GIVEN cinco ingresos fallidos seguidos sobre una cuenta
- WHEN se intenta de nuevo con la contraseña correcta
- THEN NO DEBE iniciarse sesión

### Requirement: Cierre de sesión y contraseña

La persona DEBE poder cerrar su sesión, cambiar su contraseña indicando la actual, y restablecerla
por correo si la olvidó. Cerrar sesión DEBE requerir una acción explícita, no solo abrir un enlace.
El restablecimiento NO DEBE revelar si un correo tiene cuenta.

#### Scenario: Cierre de sesión

- GIVEN una persona con sesión
- WHEN confirma el cierre de sesión
- THEN el panel DEBE volver a pedirle que ingrese

#### Scenario: Olvidé mi contraseña

- GIVEN una cuenta con correo
- WHEN pide restablecer su contraseña
- THEN DEBE recibir un correo con un enlace de un solo uso
- AND la respuesta en pantalla DEBE ser la misma para un correo sin cuenta

#### Scenario: Cambio de contraseña

- GIVEN una persona con sesión
- WHEN cambia su contraseña sin indicar correctamente la actual
- THEN la contraseña NO DEBE cambiar

### Requirement: Separado del chat

La sesión del panel NO DEBE servir para usar la API de chat, ni el token de chat para entrar al
panel.

#### Scenario: Sesión del panel en la API

- GIVEN una persona con sesión en el panel
- WHEN llama a la API de chat sin token de chat
- THEN DEBE recibir 401
