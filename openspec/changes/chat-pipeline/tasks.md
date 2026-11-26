# Tareas: flujo de chat con modelos

El usuario pidió construir el flujo junto con una zona de pruebas en el panel, antes de la API
pública. Las fases 1 a 3 y la zona de pruebas están hechas y probadas con un proveedor falso; el
proveedor real está escrito pero **no se ha probado contra la API** porque aún no hay clave.

## 1. Interfaz de modelos (`llm`)

- [x] 1.1 `core/llm/base.py`: tipos de mensaje, respuesta, consumo y errores; proveedor falso
      para pruebas (`core/llm/fake.py`)
- [x] 1.2 Salida estructurada verificada y reintento acotado ante fallos transitorios
- [x] 1.3 App `apps/llm`: perfil de modelos por cliente y por tarea, con el nombre de la variable
      de entorno de la clave; perfil por defecto; admin
- [x] 1.4 Marca por cliente de si las filas pueden salir a un proveedor externo (en el perfil)
- [x] 1.5 Pruebas de cada escenario
- [ ] 1.6 Un proveedor distinto por tarea. Hoy el perfil tiene un solo proveedor y un modelo por
      tarea; se amplía cuando haya un segundo proveedor

## 2. Catálogo (`catalog`)

- [x] 2.1 Formato YAML por fuente y dominio (`catalog/<fuente>/<dominio>.yaml`); carga a tipos
      simples en `core/catalog.py`
- [x] 2.2 Validación contra las tablas y columnas registradas, y de los ejemplos contra
      `sql-validation`; comando `validate_catalog`
- [x] 2.3 Filtrado del catálogo con el permiso efectivo (tablas, columnas, relaciones, sinónimos
      y ejemplos)
- [x] 2.4 Selección de lo relevante para una pregunta (tablas elegidas y ejemplos parecidos)
- [x] 2.5 Pruebas de cada escenario

## 3. Flujo (`query-pipeline`)

- [x] 3.1 Pasos en `core/pipeline.py`, con el proveedor falso
- [x] 3.2 Reescritura: seguimiento, fechas relativas, mensajes fuera de tema
- [x] 3.3 Elección de fuente y tablas; desenlace «sin permiso» sin revelar el esquema
- [x] 3.4 Generación y corrección de SQL sobre `run_query`
- [x] 3.5 Respuesta: con modelo, sin modelo (tabla y frase fija), sin resultados, recortada
- [ ] 3.6 Aclaración ante preguntas ambiguas: hecha cuando la ambigüedad está en la redacción.
      Falta el caso «un nombre coincide con varios registros», que exige consultar la fuente
- [x] 3.7 Mensajes de error genéricos y auditoría de todos los desenlaces
- [x] 3.8 Pruebas de cada escenario, incluidas las de inyección de instrucciones

## 4. Proveedores reales

- [x] 4.1 Proveedor Anthropic detrás de la interfaz (`core/llm/anthropic_provider.py`)
- [x] 4.3 Proveedor Gemini (`core/llm/gemini_provider.py`), pedido por el usuario porque es la
      clave que tiene hoy
- [x] 4.4 Pantalla «Modelos» en el panel: proveedor, clave de API cifrada (solo escritura),
      modelo de cada tarea y salida de filas, por cliente o por defecto
- [ ] 4.2 Prueba de humo contra las API reales. Ninguno de los dos proveedores se ha probado
      con una clave de verdad: solo con respuestas simuladas

## 5. Zona de pruebas (`playground`)

- [x] 5.1 App `apps/playground` con permiso propio; pregunta o consulta SQL con el rol elegido
- [x] 5.2 Pasos, consultas intentadas, filas, modelo, tokens y tiempos a la vista
- [x] 5.3 Auditoría con origen «zona de pruebas» y filtro por origen
- [x] 5.4 Conversación de prueba y botón para empezar de nuevo
- [x] 5.5 Pruebas de cada escenario
- [ ] 5.6 Revisar la pantalla con el usuario en el navegador

## 6. API de chat (`chat-api`)

- [x] 6.1 App `apps/conversations`: conversación y mensajes, sin filas; purga por antigüedad
- [x] 6.2 `POST /api/chat` con streaming de eventos
- [ ] 6.3 Límite de uso por usuario y una pregunta en curso a la vez
- [ ] 6.4 Valoración de la respuesta
- [ ] 6.5 Pruebas de cada escenario

## 7. Primer dominio y evaluación (`catalog`, `evals`)

- [ ] 7.1 Generador de borrador del catálogo a partir del esquema; no pisa lo revisado
- [ ] 7.2 Catálogo de Centro de Control (primer dominio): descripciones, códigos de estado,
      relaciones y ejemplos
- [ ] 7.3 Revisión del catálogo con el usuario
- [ ] 7.4 Formato del set de evaluación y comando `run_evals` con informe
- [ ] 7.5 Set inicial: al menos 30 casos, incluidos los de seguridad
- [ ] 7.6 Primera corrida y ajuste del catálogo hasta el umbral
