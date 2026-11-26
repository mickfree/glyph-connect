# Propuesta: inicio de sesión del panel

Estado: **construido a pedido del usuario; valores propuestos pendientes de confirmar**.

## Por qué

Las personas que configuran Glyph (fuentes, clientes, roles, permisos) y revisan la auditoría
necesitan una pantalla de ingreso propia, con restablecimiento de contraseña y límite de intentos.
El admin de Django solo ofrece un formulario básico, sin esas protecciones.

Este ingreso es de **operadores de Glyph**. No tiene relación con los usuarios finales del chat,
que se identifican con el token de chat que canjea cada sistema cliente (`identity`).

## Decidido por el usuario

- Usar django-allauth.

## Propuesto, sin confirmar

- Sin registro público: las cuentas las crea un administrador desde el admin.
- Ingreso con usuario o con correo.
- El admin deja de tener formulario propio y usa el ingreso de allauth.
- Tras ingresar se llega al admin, que por ahora es el panel.
- Como máximo 5 intentos fallidos por cuenta cada 5 minutos (valor por defecto de allauth).
- Sin verificación de correo y sin segundo factor por ahora.
- Las pantallas usan un estilo provisional y neutro; el diseño del panel sigue sin definir.

## Fuera del alcance

- Ingreso con Google, Microsoft u otro proveedor, y con el Auth Service de Hagemsa.
- Segundo factor (allauth lo trae; se activa cuando se pida).
- Envío real de correo: en desarrollo los correos se imprimen en la consola del servidor.

## Preguntas abiertas

1. Servidor de correo para producción (sin él no funciona «olvidé mi contraseña»).
2. Con varios procesos del servidor, el límite de intentos necesita una caché compartida (Redis o
   la base). Con un solo proceso funciona como está.
3. ¿Se exige segundo factor a quienes pueden cambiar permisos?
