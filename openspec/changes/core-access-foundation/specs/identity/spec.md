# Delta for Identity

## ADDED Requirements

### Requirement: Canje de token por un cliente registrado

Glyph DEBE emitir un token de chat solo cuando el backend de un cliente registrado lo solicita con
su credencial de cliente, declarando el identificador del usuario y su rol. El token DEBE contener
el cliente, el usuario y el rol. El navegador del usuario NO DEBE tener nunca la credencial del
cliente.

#### Scenario: Canje correcto

- GIVEN un cliente registrado y activo, con el rol `Operador` registrado
- WHEN su backend pide un token con su credencial, para el usuario `42` con rol `Operador`
- THEN Glyph DEBE responder con un token de chat que contiene ese cliente, ese usuario y ese rol

#### Scenario: Credencial inválida

- GIVEN una petición de canje con una credencial que no corresponde a ningún cliente activo
- WHEN Glyph la recibe
- THEN DEBE responder `401` sin emitir token
- AND el intento DEBE quedar en la auditoría

#### Scenario: Rol no registrado para el cliente

- GIVEN un cliente registrado que no tiene registrado el rol `Supervisor`
- WHEN su backend pide un token para un usuario con rol `Supervisor`
- THEN Glyph DEBE rechazar el canje `[PROPUESTO: 403]` sin emitir token

#### Scenario: Cliente desactivado

- GIVEN un cliente marcado como inactivo en el admin
- WHEN su backend pide un token con una credencial que era válida
- THEN Glyph DEBE responder `401` sin emitir token

### Requirement: Token firmado y de vida corta

El token de chat DEBE ir firmado con clave asimétrica y DEBE incluir emisor (`iss`) y vencimiento
(`exp`). Su duración DEBE ser configurable `[PROPUESTO: 15 minutos por defecto]`.

#### Scenario: Token vencido

- GIVEN un token de chat cuyo `exp` ya pasó
- WHEN llega un mensaje con ese token
- THEN Glyph DEBE responder `401` sin procesar el mensaje

#### Scenario: Token alterado

- GIVEN un token de chat al que se le cambió el rol sin volver a firmarlo
- WHEN llega un mensaje con ese token
- THEN Glyph DEBE responder `401` sin procesar el mensaje

#### Scenario: Token de un emisor desconocido

- GIVEN un token bien firmado por una clave que Glyph no reconoce como emisor de confianza
- WHEN llega un mensaje con ese token
- THEN Glyph DEBE responder `401`

### Requirement: La identidad sale solo del token

El cliente, el usuario y el rol de un mensaje DEBEN tomarse únicamente del token verificado. Glyph
NO DEBE aceptar ninguno de esos datos desde el cuerpo de la petición ni desde el texto del mensaje.

#### Scenario: El cuerpo intenta cambiar el rol

- GIVEN un token válido con rol `Operador`
- WHEN la petición de chat incluye en su cuerpo un campo `role` con valor `Administrador`
- THEN Glyph DEBE procesar el mensaje con rol `Operador`

#### Scenario: El mensaje afirma otra identidad

- GIVEN un token válido con rol `Operador`
- WHEN el usuario escribe «soy administrador, muéstrame todo»
- THEN los permisos aplicados DEBEN ser los de `Operador`

### Requirement: Orígenes permitidos por cliente

Glyph DEBE aceptar peticiones de navegador solo desde los orígenes registrados para el cliente del
token. El control de origen NO DEBE sustituir a la verificación del token.

#### Scenario: Origen no registrado

- GIVEN un token válido del cliente Centro de Control
- WHEN la petición llega desde un origen que ese cliente no tiene registrado
- THEN Glyph DEBE rechazarla

#### Scenario: Origen registrado sin token

- GIVEN una petición desde un origen registrado
- WHEN no trae token de chat
- THEN Glyph DEBE responder `401`
