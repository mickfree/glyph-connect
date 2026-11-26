# Tareas: clave de la fuente desde el panel, cifrada

## 1. Cifrado (`core/secrets.py`)

- [x] 1.1 Cifrar, descifrar y volver a cifrar con una lista de llaves (la primera cifra, todas
      descifran), sin depender de Django
- [x] 1.2 Errores que nombran la variable de la llave y nunca citan el secreto ni la llave
- [x] 1.3 Pruebas: ida y vuelta, llave ausente o inválida, otra llave, valor alterado, rotación

## 2. Ejecución (`core/execution.py`)

- [x] 2.1 `SourceConnection` acepta la clave ya descifrada, fuera de su `repr`
- [x] 2.2 Fuente sin clave ni variable: falla sin abrir conexión
- [x] 2.3 Pruebas de los escenarios nuevos contra PostgreSQL y MySQL

## 3. Fuentes (`apps/sources`)

- [x] 3.1 Campo `password_encrypted` (no editable) y `password_env_var` opcional; migración
- [x] 3.2 `DataSource.connection()` descifra, y convierte un fallo de la llave en un error de
      ejecución que el panel muestra
- [x] 3.3 Formulario: campo de clave de solo escritura, sin el campo de variable de entorno
- [x] 3.8 Borrar una fuente desde su ficha, con aviso de lo que se pierde y registro del cambio
- [x] 3.4 Ficha de la fuente: indica cómo está la clave sin mostrarla
- [x] 3.5 Admin: muestra si hay clave guardada; no permite escribirla
- [x] 3.6 Comandos `generate_secrets_key` y `reencrypt_source_passwords`
- [x] 3.7 Pruebas de cada escenario del panel

## 4. Documentación

- [x] 4.1 `.env.example`, README y contexto de `openspec/config.yaml`

## 5. Pendiente con el usuario

- [ ] 5.1 Revisar el formulario en el navegador
- [ ] 5.2 Confirmar lo propuesto: la variable de entorno queda solo en el admin
- [ ] 5.3 Decidir dónde vive y quién respalda la llave en producción (pregunta abierta 1)
