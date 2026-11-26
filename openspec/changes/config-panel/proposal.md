# Propuesta: panel de configuración

Estado: **construido a pedido del usuario; valores propuestos pendientes de confirmar**.

## Por qué

La configuración de Glyph (fuentes, clientes, roles, permisos) y la consulta de la auditoría se
hacían en el admin de Django, que no está pensado para marcar permisos tabla por tabla ni para
quien no conoce los modelos. El panel propio cubre esas tareas con pantallas a medida y con el
diseño aprobado en el inicio de sesión. Incluye la matriz de permisos por rol, pendiente desde
`core-access-foundation` (tarea 3.4).

## Decidido por el usuario

- Diseño inspirado en la referencia que envió: fondo gris cálido, panel blanco, acento coral.
- htmx en todas las pantallas.
- Vistas como funciones: la consulta, el `Paginator` cuando hace falta, y en la misma función
  `request.htmx` para devolver solo el fragmento que cambia.
- django-cotton para los componentes repetidos (cabecera, tabla, vacío, botón, paginador…).
- Iconos de Tabler Icons desde su CDN.

## Propuesto, sin confirmar

- El acceso exige cuenta de personal y, además, los permisos de Django de cada modelo: quien solo
  tiene permiso de ver no puede guardar.
- Cada cambio de configuración queda en el registro de cambios de Django (quién y qué), igual que
  en el admin. El valor de una credencial nunca se registra.
- Desde el panel no se borran fuentes ni clientes: se desactivan. Sí se borran roles, con aviso.
- El permiso de una tabla se guarda por tabla (botón Guardar), no casilla por casilla.
- La versión de Tabler Icons va fijada (3.31.0) para que una actualización no cambie el panel.
- El admin de Django sigue disponible para superusuarios, como respaldo.

## Fuera del alcance

- Gestión de cuentas del panel (alta de usuarios y sus permisos): sigue en el admin.
- Pantallas del flujo de chat: perfil de modelos, catálogo y evaluaciones (cambio `chat-pipeline`).
- Zona de pruebas para hacer preguntas desde el panel.

## Preguntas abiertas

1. Los iconos dependen de internet (CDN). Si el panel debe funcionar en una red sin salida, hay
   que copiar la fuente de iconos al proyecto.
2. ¿Quiénes usarán el panel y con qué permisos? Hoy basta ser superusuario; conviene definir
   grupos (por ejemplo: quien configura y quien solo revisa la auditoría).
