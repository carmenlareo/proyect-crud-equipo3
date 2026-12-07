# Gestión de errores HTTP (#18)

## Respuestas de la API

| Código | Cuándo se utiliza | Respuesta |
|---|---|---|
| 404 | Recurso solicitado o referencia requerida inexistente. | `{"detail":"…"}` con un mensaje de negocio. |
| 409 | Email duplicado, variante repetida, stock insuficiente o conflicto de integridad conocido. | `{"detail":"…"}` sin detalles de PostgreSQL. |
| 422 | Entrada que no supera la validación de FastAPI/Pydantic. | Lista `detail` con `loc`, `type` y un mensaje fijo; sin `input`, `body` ni `ctx`. |
| 500 | Fallo inesperado o error de base de datos no clasificado como conflicto. | Mensaje genérico. |

Estas respuestas están descritas en OpenAPI/Swagger. No se convierte cualquier
ValueError en 400 ni cualquier LookupError en 404: también pueden indicar un
fallo de programación. Los servicios emplean RecursoNoEncontradoError o
ConflictoError para las situaciones previstas. ReglaNegocioError conserva la
posibilidad de un código explícito para otras reglas documentadas.

## Recorrido del error

1. El router recibe los datos validados y llama al servicio.
2. El servicio detecta una regla de negocio o recibe una excepción de PostgreSQL.
3. La dependencia get_db hace rollback ante excepciones y cierra la sesión en finally.
4. Los manejadores registrados en main.py construyen la respuesta JSON.

El rollback solo revierte trabajo pendiente, no commits ya confirmados. Los
servicios mantienen sus commits explícitos. Esta tarea no cambia la máquina de
estados de pedidos ni acredita toda la concurrencia del CRUD.

El email duplicado se reconoce con SQLSTATE 23505 y la restricción
clientes_email_key, tanto al crear como al actualizar clientes. El manejador de
integridad devuelve un conflicto genérico para unicidad (23505) y referencias
(23503), sin copiar mensajes originales. El resto de errores de integridad
continúa como error interno; no se atribuye automáticamente a una entrada inválida.

## Información privada y logs

Los manejadores de errores internos usan mensajes de log fijos. No incluyen
URL, query string, cuerpo, SQL, credenciales ni el texto original del error en
la respuesta. El SafeFormatter del proyecto omite mensajes y trazas de las
excepciones registradas mediante logger.exception. El motor de la aplicación
usa echo=False y hide_parameters=True para evitar registrar parámetros SQL.

Esto no sustituye la disciplina del equipo: no añadir datos privados a mensajes
de negocio, HTTPException, logs o herramientas externas.

## Comprobaciones sin PostgreSQL

Desde la raíz, en Git Bash de Windows:

```bash
.venv/Scripts/python.exe -m pytest --noconftest app/tests/test_http_errors.py app/tests/test_logger.py -q
```

`--noconftest` es intencionado: evita cargar la infraestructura general que
recrea zapateria_test incluso para pruebas que no necesitan datos. Aquí se
comprueban rollback/cierre con sesiones simuladas, contratos de errores,
protección de respuestas, OpenAPI y el logger. No se abre una conexión PostgreSQL.

## Comprobaciones HTTP con PostgreSQL real

```bash
RUN_HTTP_POSTGRES=1 .venv/Scripts/python.exe -m unittest app.tests.test_http_postgres -v
```

Esta ejecución usa unittest y no carga conftest.py. Solo admite PostgreSQL local
y fija zapateria_test como destino. La conexión de administración a postgres
comprueba si esa base existe y la crea únicamente cuando falta. No elimina bases.

Cada ejecución crea un esquema http_errors_<identificador aleatorio>, aplica
001_esquema.sql allí y fija ese esquema como search_path sin recurrir a public.
Las peticiones pasan por los servicios, SQLAlchemy y PostgreSQL reales.
La dependencia usa sesiones conectadas exclusivamente a ese esquema. Al terminar,
se elimina solo ese esquema propio. Las tablas preexistentes y zapateria_dev no
se limpian ni se cargan con datos de prueba. zapateria_test puede quedar creada
y vacía si no existía antes. No ejecutar en paralelo con la suite general, que
recrea esa base completa.

Se verifica: 404 de los cuatro recursos y de referencias inexistentes; 409 de
emails duplicados al crear/actualizar y de variantes duplicadas; rollback de
pedido y stock ante existencias insuficientes; 422 sin inserción ni eco de datos.
También se comprueba que la API pueda atender operaciones posteriores a un error.

## Evidencia local del 7 de diciembre de 2026

- 14 pruebas unitarias/de contrato de errores: correctas.
- 7 pruebas de integración HTTP con PostgreSQL real: correctas.
- En la primera integración se detectó una consulta de pedidos que llamaba al
  método inexistente Session.scalar_one_or_none. Se corrigió a
  db.execute(stmt).scalar_one_or_none() y se repitieron los casos.
- Estas comprobaciones no acreditan toda la suite general ni todas las reglas
  de negocio. No se ejecutó el borrado/recreación global de conftest.py.
