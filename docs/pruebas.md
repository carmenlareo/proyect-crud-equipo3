#Cómo ejecutar las pruebas

## Ejecución vigente: suite completa aislada (15/12/2026)

Usar `python scripts/verify_advanced.py` con Python 3.12 y Docker Linux.
El ejecutor prepara PostgreSQL y Redis exclusivos; no usa `zapateria_dev`.
Resultado: **525 pruebas y 138 subpruebas superadas; cero casos omitidos**.
La suite completa requiere la autorización técnica `RUN_FULL_POSTGRES_TESTS=1`,
que el ejecutor establece solo para sus servicios temporales.
La [guía avanzada](verificacion-avanzado.md) explica requisitos, evidencias y límites.

Los resultados y comandos fechados que siguen se conservan como historial;
para repetir la verificación completa se recomienda el ejecutor anterior.


## Preparación del entorno de pruebas

Abrir una terminal desde la raíz del proyecto
`proyect-crud-equipo3`.

Crear el entorno virtual si todavía no existe:

```bash
python3 -m venv .venv
```

Activarlo en macOS o Linux:

```bash
source .venv/bin/activate
```

En Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Instalar las dependencias:

```bash
python -m pip install -r requirements.txt
```

Comprobar que PostgreSQL está iniciado y que las
variables de conexión están configuradas en `.env`.

Consultar la guía de configuración:

[Conectar la API a PostgreSQL](../database/README.md#conectar-la-api-a-postgresql).

No es necesario crear manualmente `zapateria_test`
ni cargar los scripts SQL.

Las fixtures de pytest crean la base de pruebas,
comprueban su nombre y cargan automáticamente el esquema.

La base `zapateria_test` se elimina y se vuelve a crear
al comenzar la sesión de pruebas, y se elimina al finalizar.

No almacenar información permanente en esta base ni
ejecutar varias sesiones de pruebas simultáneamente
contra la misma instancia de PostgreSQL.

No modificar `DB_NAME` en `.env` para ejecutar los tests.

## Objetivo

Ejecutar los tests con una base PostgreSQL **aislada** llamada
`zapateria_test`, sin modificar los datos de `zapateria_dev`.

## Requisitos previos

- PostgreSQL iniciado.
- Entorno virtual de Python activado.
- Dependencias del proyecto instaladas.
- Variables de conexión configuradas en el archivo `.env`.
- Usuario de PostgreSQL con permisos para crear y eliminar
  la base de datos de pruebas.

## Cómo ejecutar

Desde la raíz del proyecto:

```bash
python -m pytest app/tests
```

## Funcionamiento del entorno de pruebas

Las fixtures definidas en `app/tests/conftest.py` se encargan de:

1. Crear una base de datos independiente llamada `zapateria_test`.
2. Comprobar la base de datos a la que se establece la conexión.
3. Cargar el esquema desde `database/001_esquema.sql`,
   incluyendo el trigger de generación de SKU.
4. Limpiar los datos antes de cada prueba, manteniendo el esquema.
5. Sustituir la dependencia de conexión de FastAPI cuando
   se utiliza TestClient.
6. Restaurar las dependencias originales al finalizar cada
   prueba que utiliza TestClient.
7. Eliminar la base de datos de pruebas al finalizar la sesión.

## Medidas de seguridad

- La creación y eliminación de la base de datos solo se
  permiten cuando su nombre es `zapateria_test`.
- Antes de ejecutar TRUNCATE, se comprueba la base de datos
  efectiva mediante `SELECT current_database()`.
- Si la base de datos no es `zapateria_test`, se cancela
  la operación mediante RuntimeError.
- Las protecciones se comprueban mediante simulaciones,
  sin ejecutar operaciones destructivas sobre `zapateria_dev`.
- No es necesario modificar el archivo `.env` para ejecutar
  las pruebas.

## Pruebas implementadas

| Prueba | Resultado |
| --- | --- |
| Conexión a zapateria_test | Correcto |
| Existencia del trigger SKU | Correcto |
| Generación automática del SKU | Correcto |
| Limpieza de datos entre pruebas | Correcto |
| Rechazo de precio negativo | Correcto |
| Rechazo de stock negativo | Correcto |
| Rechazo de talla no permitida | Correcto |
| Rechazo de modelo sin código SKU | Correcto |
| Protección contra eliminación de otra base de datos | Correcto |
| Protección contra limpieza de otra base de datos | Correcto |
| Sustitución de la dependencia mediante TestClient | Correcto |
| Restauración de la dependencia original | Correcto |

## Resultado de la ejecución

Comando ejecutado:

```bash
python -m pytest app/tests
```

Resultado obtenido:

```text
22 passed in 1.04s
```

- Pruebas de base de datos e infraestructura: 12.
- Pruebas de logging: 10.
- Total de pruebas superadas: 22.
- Pruebas fallidas: 0.
- Tiempo de ejecución: 1.04 segundos.

## Alcance y consideraciones

Las comprobaciones de aislamiento y restauración de
dependencias se han realizado en el orden habitual de
ejecución de las pruebas.

El entorno está diseñado para ejecuciones secuenciales.
No se ha comprobado la ejecución simultánea de varias
sesiones de pruebas sobre la misma base de datos.

La base `zapateria_test` es desechable y no debe utilizarse
para almacenar información permanente.

## Consultar y paginar clientes

`GET /clientes/` devuelve los clientes en orden ascendente por ID.

- `skip`: desplazamiento; por defecto `0`, mínimo `0`.
- `limit`: tamaño de página; por defecto `100`, entre `1` y `200`.
- `solo_activos`: por defecto `false`, incluye activos e inactivos. Con `true`, devuelve solo los activos.

`GET /clientes/{cliente_id}` devuelve el cliente solicitado o `404` si no existe.

Pruebas de esta tarea:

```bash
python -m pytest app/tests/test_clientes_consulta.py -q
python -m pytest app/tests -q
```

Resultados comprobados:

- `python -m pytest app/tests/test_clientes_consulta.py -q` — 7 passed in 3.20s.
- `python -m pytest app/tests -q` — 85 passed, 28 skipped, 11 subtests passed in 12.82s.

## Actualizar y desactivar clientes

`PATCH /clientes/{cliente_id}` actualiza solo los campos enviados. Normaliza el correo y devuelve `404` si el cliente no existe, `409` si el correo ya pertenece a otro cliente y `422` si los datos no son válidos.

`DELETE /clientes/{cliente_id}` desactiva al cliente marcándolo como inactivo; conserva su registro y sus pedidos. Para reactivarlo, usa `PATCH /clientes/{cliente_id}` con `{"activo": true}`. El filtro `solo_activos=true` lo excluye mientras está desactivado y vuelve a mostrarlo tras reactivarlo.

Swagger documenta los códigos `404`, `409` y `422` del `PATCH`, y el `404` del `DELETE`.

Pruebas ejecutadas:

```bash
python -m pytest app/tests/test_clientes.py -q
python -m pytest app/tests -q
```

Resultados comprobados:

- `python -m pytest app/tests/test_clientes.py -q` — 11 passed.
- `python -m pytest app/tests -q` — 92 passed, 28 skipped, 11 subtests passed in 15.37s.

## Archivos relacionados

- `app/tests/conftest.py`
- `app/tests/test_database.py`
- `app/tests/test_logger.py`
- `database/001_esquema.sql`
- `docs/pruebas.md`

## Verificación de Swagger

Se inició la aplicación mediante el comando:

```bash
python -m uvicorn app.main:app --reload
```

Se comprobó el acceso a la documentación interactiva:

http://127.0.0.1:8000/docs

Resultado: Swagger carga correctamente y muestra los
18 endpoints de Health, Clientes, Productos, Variantes
y Pedidos, junto con sus esquemas.

No ha sido necesario modificar Swagger, ya que esta
tarea afecta exclusivamente a la infraestructura de pruebas.

La revisión fue visual, sin ejecutar operaciones sobre
la base de datos de desarrollo.


## Registro de clientes

El endpoint `POST /clientes/` registra clientes y devuelve `201`. Normaliza el email; si ya existe, devuelve `409`. Un email inválido o un nombre vacío devuelve `422`. El teléfono es opcional.

Swagger: iniciar la API con `python -m uvicorn app.main:app --reload` y abrir `/docs`. Se comprobaron las respuestas `201`, `409` y `422`.

Pruebas, ejecutadas sobre `zapateria_test`:

- `python -m pytest app/tests/test_clientes.py -q` — 4 pruebas aprobadas.
- `python -m pytest app/tests -q` — 26 pruebas aprobadas, comprobado el 6 de diciembre de 2026.

## Registro de modelos de calzado (tarea 11, issue #31)

El endpoint `POST /productos/` permite registrar modelos de calzado y devuelve `201 Created`.

El nombre y el precio son obligatorios. El precio debe ser positivo y admite hasta dos decimales. La marca y la descripción son opcionales. El producto está activo por defecto.

El catálogo inicial incluye Zapatilla Sol, Zapato Terra y Bota Luna.

### Limitación del mapa de SKU

El registro de productos no restringe los nombres al catálogo inicial. Sin embargo, el trigger de generación de SKU únicamente contempla los prefijos SOL, TERRA y LUNA.

Para crear variantes de modelos adicionales, será necesario ampliar el mapa de SKU del trigger en PostgreSQL.

### Pruebas realizadas

Las pruebas se ejecutaron sobre `zapateria_test`, sin modificar los datos de `zapateria_dev`.

Comando ejecutado:

`python -m pytest app/tests/test_productos.py -v`

Resultado obtenido:

`22 passed in 1.21s`

- Pruebas superadas: 22.
- Pruebas fallidas: 0.
- Fecha: 9 de diciembre de 2026.

Se comprobó el registro válido, los campos opcionales, las validaciones, el catálogo inicial, la normalización del nombre y la persistencia en PostgreSQL.

### Verificación de Swagger

Se actualizó la descripción del endpoint de registro de productos, incluyendo la limitación del mapa de SKU.

Comando utilizado:

`python -m uvicorn app.main:app --reload`

Se verificó visualmente la documentación en http://127.0.0.1:8000/docs, sin ejecutar operaciones sobre la base de datos de desarrollo.

### Verificación de integración con el proyecto

Se ejecutó la suite general de pruebas para comprobar la compatibilidad de los cambios con las funcionalidades existentes.

Comando ejecutado:

`python -m pytest app/tests -v`

Resultado obtenido:

`100 passed, 28 skipped, 11 subtests passed in 2.08s`

- Pruebas recopiladas: 128.
- Pruebas superadas: 100.
- Pruebas omitidas: 28.
- Pruebas fallidas: 0.
- Subpruebas superadas: 11.
- Tiempo de ejecución: 2.08 segundos.
- Fecha: 9 de diciembre de 2026.

Las 22 pruebas de registro de productos se superaron también durante la ejecución general. Las pruebas omitidas no se consideran verificadas en esta ejecución.

### Verificación posterior a la integración con develop

Tras incorporar los últimos cambios de `develop` a la rama `valentina`, se ejecutó nuevamente la suite general de pruebas.

Comando ejecutado:

`python -m pytest app/tests -v`

Resultado obtenido:

`155 passed, 57 skipped, 11 subtests passed in 3.14s`

- Pruebas totales: 212.
- Pruebas superadas: 155.
- Pruebas omitidas: 57.
- Pruebas fallidas: 0.
- Subpruebas superadas: 11.
- Tiempo de ejecución: 3.14 segundos.
- Fecha: 9 de diciembre de 2026.

La integración se realizó sin conflictos y no se detectaron fallos en las pruebas ejecutadas. Las pruebas omitidas no se consideran verificadas.


## Consultar y paginar catálogo (tarea 12, issue #32)

Se ampliaron los endpoints existentes de consulta del catálogo
sin duplicar rutas ni modificar el formato de respuesta.

Se incorporaron los filtros de talla, color y disponibilidad
al listado de variantes, manteniendo los filtros anteriores.

La paginación conserva el contrato utilizado en clientes:
skip, limit y orden estable por ID ascendente.

### Pruebas realizadas

Las pruebas se ejecutaron sobre `zapateria_test`, sin modificar
los datos de `zapateria_dev`.

Archivos de pruebas incorporados:

- `app/tests/test_productos_consulta.py`
- `app/tests/test_variantes_consulta.py`

Comandos ejecutados:

```bash
python -m pytest app/tests/test_productos_consulta.py -v
python -m pytest app/tests/test_variantes_consulta.py -v
```

Resultados obtenidos:

- Consulta de productos: 8 passed.
- Consulta de variantes: 23 passed.
- Total de pruebas nuevas superadas: 31.
- Pruebas fallidas: 0.
- Fecha: 11 de diciembre de 2026.

### Casos comprobados

- Listado vacío de productos y variantes.
- Consulta individual por ID.
- Consulta de variantes por SKU.
- Recursos inexistentes.
- Filtros por modelo, talla y color.
- Filtros combinados.
- Variantes disponibles y no disponibles.
- Validación de parámetros incorrectos.
- Paginación y orden estable.
- Aplicación de filtros antes de paginar.
- Compatibilidad con los filtros de estado existentes.
- Rechazo de filtros contradictorios.
- Precio común por modelo y stock independiente por variante.

### Verificación conjunta de las tareas 11 y 12

Comando ejecutado:

```bash
python -m pytest app/tests/test_productos.py app/tests/test_productos_consulta.py app/tests/test_variantes_consulta.py -v
```

Resultado obtenido:

`53 passed`

- Registro de productos: 22 pruebas.
- Consulta de productos: 8 pruebas.
- Consulta de variantes: 23 pruebas.
- Pruebas fallidas: 0.

### Verificación de integración con el proyecto

Comando ejecutado:

```bash
python -m pytest app/tests -v
```

Resultado obtenido:

`186 passed, 57 skipped, 11 subtests passed`

- Pruebas totales: 243.
- Pruebas superadas: 186.
- Pruebas omitidas: 57.
- Pruebas fallidas: 0.
- Subpruebas superadas: 11.
- Fecha: 11 de diciembre de 2026.

No se detectaron regresiones en las pruebas ejecutadas.
Las pruebas omitidas no se consideran verificadas.

### Verificación de Swagger

Se actualizaron las descripciones de los endpoints:

- `GET /productos/`
- `GET /variantes/`

Se documentaron los filtros, la paginación, la disponibilidad,
el orden estable y las respuestas HTTP correspondientes.

Comando utilizado:

```bash
python -m uvicorn app.main:app --reload
```

Se verificó visualmente la documentación en:

http://127.0.0.1:8000/docs

Swagger muestra correctamente los nuevos parámetros y sus
valores permitidos, conservando el contrato de respuesta.

La revisión fue visual, sin ejecutar operaciones sobre
la base de datos de desarrollo.

### Verificación final antes del commit

Fecha: 13 de diciembre de 2026.

Tras revisar el código, la documentación y corregir los detalles de formato, se ejecutó nuevamente la suite general de pruebas.

Comando ejecutado:

```bash
python -m pytest app/tests -v
```

Resultado obtenido:

`186 passed, 57 skipped, 11 subtests passed in 4.08s`

No se detectaron fallos ni regresiones en las pruebas ejecutadas. Las pruebas omitidas no se consideran verificadas.

### Verificación posterior a la integración con develop

Fecha: 13 de diciembre de 2026.

Se integraron los últimos cambios de `origin/develop` en la rama `valentina`.

Durante la integración se produjo un conflicto de contenido en `docs/pruebas.md`, que se resolvió conservando la documentación de ambas ramas. También se corrigió el cierre de un bloque de código Markdown.

Comando ejecutado:

```bash
python -m pytest app/tests -v
```

Resultado obtenido:

`212 passed, 87 skipped, 11 subtests passed in 5.81s`

- Pruebas totales: 299.
- Pruebas superadas: 212.
- Pruebas omitidas: 87.
- Pruebas fallidas: 0.
- Subpruebas superadas: 11.

Las pruebas se ejecutaron sobre `zapateria_test`. No se detectaron fallos ni regresiones en las pruebas ejecutadas. Las pruebas omitidas no se consideran verificadas.

## Consulta de pedidos e importes

`GET /pedidos/` devuelve los pedidos con el cliente, los detalles y el importe total. Si no hay pedidos, devuelve una lista vacía.

`GET /pedidos/{pedido_id}` devuelve el pedido solicitado o `404` si no existe. Cada detalle incluye la variante y el precio unitario histórico. El subtotal se calcula con ese precio y la cantidad; el total es la suma de los subtotales. Los importes se expresan con dos decimales.

Se comprobó que cambiar el precio actual del producto después de crear el pedido no modifica los importes históricos del pedido.

Prueba ejecutada:

```text
python -m pytest app/tests/test_pedidos.py -q
3 passed
```

## Filtrar y paginar pedidos

`GET /pedidos/` permite filtrar los pedidos y paginar los resultados.

Parámetros opcionales:

- `cliente_id`: ID positivo del cliente.
- `estado`: `pendiente`, `completado` o `cancelado`.
- `fecha_desde` y `fecha_hasta`: fechas ISO 8601 con zona horaria. Ambos límites son inclusivos y `fecha_desde` no puede ser posterior a `fecha_hasta`.

Parámetros de paginación:

- `skip`: desplazamiento; por defecto `0`, mínimo `0`.
- `limit`: tamaño de página; por defecto `100`, entre `1` y `200`.

Los resultados se ordenan por fecha de creación e ID descendentes. La respuesta incluye `items`, `total`, `skip` y `limit`. `total` cuenta las coincidencias que cumplen los filtros antes de aplicar la paginación. Los parámetros inválidos devuelven `422`; sin coincidencias, `items` es una lista vacía y `total` es `0`.

Pruebas ejecutadas:

- `python -m pytest app/tests/test_pedidos.py -q` — 5 passed.
- `python -m pytest app/tests -q` — 160 passed, 57 skipped, 11 subtests passed in 26.34s.

Se comprobó en Swagger que `GET /pedidos/` muestra los seis parámetros y el esquema `{items, total, skip, limit}`.


## Exportar pedidos a CSV (issue #44)

`GET /pedidos/exportar` descarga todos los pedidos que coinciden con los filtros de cliente, estado y fechas. La exportación ignora `skip` y `limit`, por lo que incluye todas las coincidencias filtradas.

El CSV contiene las columnas `id`, `fecha_creacion`, `cliente`, `estado` y `total`. Se genera en UTF-8 con BOM, con tipo HTTP `text/csv; charset=utf-8` y nombre de descarga `pedidos.csv`. Si no hay coincidencias, devuelve el archivo con la cabecera y sin filas. Los parámetros inválidos devuelven `422`.

La escritura escapa los valores CSV y antepone una comilla simple a los nombres de cliente que podrían interpretarse como fórmulas en una hoja de cálculo.

Pruebas ejecutadas sobre `zapateria_test`:

- `python -m pytest app/tests/test_pedidos.py -q` — 8 passed.
- `python -m pytest app/tests -q` — 181 passed, 87 skipped, 11 subtests passed in 30.00s.

Se verificó en Swagger que `GET /pedidos/exportar` muestra los cuatro filtros, documenta las respuestas `200` y `422`, y no expone parámetros de paginación.


## Actualizar y desactivar modelos (tarea 13, issue #33)

Fecha de verificación: 14/12/2026.

### Objetivo

Verificar la actualización parcial, desactivación y
reactivación de modelos de calzado, conservando su
identidad, variantes, stock e historial de pedidos.

### Reglas de negocio

- El precio debe ser mayor que cero y tener como máximo
  dos decimales.
- La marca y la descripción pueden actualizarse o
  establecerse como nulas.
- Los campos omitidos conservan su valor anterior.
- El nombre, el precio y el estado activo no admiten
  valores nulos explícitos.
- La desactivación no elimina físicamente el modelo.
- La reactivación conserva el identificador original.
- Los modelos inactivos siguen siendo consultables.
- El filtro `solo_activos=true` excluye los modelos
  inactivos.
- Las variantes conservan sus SKU, stock y estado propio.
- Un modelo inactivo no está disponible para nuevos pedidos.
- Los pedidos anteriores conservan sus precios históricos.
- Los nuevos pedidos utilizan el precio vigente del modelo.

### Protección del nombre y generación del SKU

Se revisó la función PostgreSQL `asignar_sku_variante()`
del archivo `database/001_esquema.sql`.

El nombre del modelo interviene en la generación del SKU:

| Modelo | Prefijo SKU |
| --- | --- |
| Zapatilla Sol | SOL |
| Zapato Terra | TERRA |
| Bota Luna | LUNA |

Como criterio preventivo, se bloquea el cambio de nombre
de los modelos existentes mediante HTTP 409.

Se permite enviar nuevamente el mismo nombre.

Antes de permitir renombrados o ampliar el catálogo
con modelos que necesiten generar variantes, deberá
revisarse el mapa de códigos SKU y garantizarse la
conservación de los identificadores históricos.

No se modifica la función SQL en esta tarea.

El criterio de protección del nombre y reactivación
queda pendiente de ratificación por el equipo.

### Contrato HTTP

Endpoint: `PATCH /productos/{producto_id}`.

| Código | Resultado |
| --- | --- |
| 200 | Actualización correcta |
| 404 | Modelo inexistente |
| 409 | Cambio de nombre no permitido |
| 422 | Datos de actualización inválidos |

### Pruebas automatizadas

Archivo: `app/tests/test_productos_actualizacion.py`.

| Grupo de pruebas | Cantidad |
| --- | ---: |
| Actualización de datos | 5 |
| Validaciones de datos | 13 |
| Protección del nombre | 2 |
| Desactivación y reactivación | 3 |
| Conservación de variantes | 1 |
| Historial de pedidos | 1 |
| Total | 25 |

Comando ejecutado:

```bash
python -m pytest app/tests/test_productos_actualizacion.py -v
```

Resultado:

```text
25 passed
```

### Verificación del historial

Se comprobó el siguiente escenario:

1. Creación de un modelo con precio de 49.90 y stock de 10.
2. Creación de un pedido de dos unidades por 99.80.
3. Actualización del precio del modelo a 59.90.
4. Desactivación del modelo.
5. Rechazo de nuevos pedidos mediante HTTP 409.
6. Conservación del stock de 8 unidades.
7. Reactivación del mismo modelo.
8. Creación de un nuevo pedido por 119.80.
9. Conservación del importe histórico de 99.80.
10. Verificación del stock final de 6 unidades.

### Suite general

Comando ejecutado:

```bash
python -m pytest app/tests -v
```

Resultado:

```text
237 passed, 87 skipped, 11 subtests passed in 9.42s
```

- Pruebas superadas: 237.
- Pruebas omitidas: 87.
- Pruebas fallidas: 0.
- Subpruebas superadas: 11.

Las pruebas se ejecutaron sobre `zapateria_test`,
sin limpiar ni modificar `zapateria_dev`.

No se detectaron regresiones en las pruebas ejecutadas.
Las pruebas omitidas no se consideran verificadas.

### Verificación de Swagger

Se inició la aplicación mediante:

```bash
python -m uvicorn app.main:app --reload
```

Se verificó visualmente la documentación en
`http://127.0.0.1:8000/docs`.

El endpoint PATCH documenta la actualización parcial,
la desactivación, la reactivación, la protección del
nombre y la conservación del historial.

No se realizaron peticiones de modificación desde Swagger.

## Integración de usuarios, catálogo y exportación CSV (PR #87)

La exportación CSV conserva los filtros, el BOM UTF-8 y los importes históricos.
Ahora exige autenticación y aplica el mismo filtro de propietario que el listado:
el administrador puede consultar todos los pedidos y el usuario solo los asociados
a su ficha. El recuento de la paginación utiliza ese mismo filtro.

Las pruebas nuevas del catálogo usan `admin_client`; el cliente sin autenticar
se conserva para comprobar respuestas 401. Las pruebas PostgreSQL optativas cargan
001, 004 y 005 dentro de un esquema temporal exclusivo, sin limpiar `public` ni
borrar bases existentes. La comprobación específica del CSV utiliza JWT reales,
usuarios ficticios y confirma que prevalece el rol almacenado en PostgreSQL.

Pruebas unitarias de la integración:

```bash
python -m pytest --noconftest -p no:cacheprovider -q app/tests/test_logger.py app/tests/test_http_errors.py app/tests/test_variante_create.py app/tests/test_variante_lifecycle.py app/tests/test_stock.py app/tests/test_pedido_create.py app/tests/test_pedido_estado.py app/tests/test_pedidos_cancelar.py app/tests/test_pedidos_exportar_permisos.py
```

Comprobación PostgreSQL específica del CSV (requiere configuración local y
`JWT_SECRET_KEY`; activar `RUN_HTTP_POSTGRES=1` en la terminal):

```bash
python -m unittest app.tests.test_pedidos_exportar_postgres -v
```

Resultados observados durante la integración: 132 pruebas unitarias y 11
subpruebas; 64 pruebas de catálogo/pedidos con fixtures externas aisladas;
90 ejecuciones PostgreSQL, incluidas comprobaciones base repetidas por herencia.
No se ejecutó la suite general con las fixtures que borran `zapateria_test`.
No se aplicaron migraciones a `zapateria_dev`.

### Protección de fichas de cliente sin propietario

La creación de pedidos ya no vincula automáticamente una ficha sin propietario
al usuario que indique su ID. Un usuario normal necesita una vinculación previa;
si la ficha no tiene propietario o pertenece a otra persona, recibe 403 antes
de modificar el stock, los pedidos o la asociación. El administrador conserva
la gestión de pedidos de esas fichas, sin asignárselas automáticamente.

La vinculación de fichas antiguas requiere un procedimiento administrativo con
comprobación de identidad; esta corrección no crea un endpoint de vinculación
ni verifica la identidad por coincidencia del correo. El mensaje de /clientes/me
ya no promete una asociación automática al realizar el primer pedido.
Comprobación de la corrección de propiedad: 134 pruebas unitarias y 11
subpruebas superadas, más 28 ejecuciones PostgreSQL de permisos, exportación y
creación de pedidos (incluyen comprobaciones base heredadas). Los casos nuevos
rechazan fichas sin propietario con y sin historial, comprueban que no cambian
pedidos, detalles, stock ni asociación, y conservan la creación/cancelación del
propietario y la gestión del administrador.

La prueba unitaria específica se ejecuta con:

```bash
python -m pytest --noconftest -p no:cacheprovider -q app/tests/test_pedido_propiedad.py
```

Los casos PostgreSQL están en `test_pedidos_exportar_postgres.py`; usar el
comando optativo anterior con `RUN_HTTP_POSTGRES=1`, nunca la suite general para
estas comprobaciones aisladas. No se modificó `zapateria_dev`.

## Entregas #49 y #50: permisos y catálogo cacheado

Matriz de acceso, alta de ficha propia y comandos: [permisos.md](permisos.md).
Instalación opcional, revisión transaccional, recuperación y medida de consultas:
[cache.md](cache.md). Los comandos usan --noconftest o unittest para evitar las
fixtures que recrean la base de pruebas.

Validación conjunta: 225 pruebas unitarias/regresión y 11 subpruebas, 97
ejecuciones PostgreSQL con doble de Redis y 20 con Redis real (incluyen checks
base heredados). La medida distingue SELECT del catálogo de SELECT técnicos:
2 lecturas idénticas pasan de 2 a 1 SELECT del catálogo, pero los SELECT totales
pasan de 2 a 3 por la comprobación de revisión. No se afirma una mejora de latencia.
No se ejecutó la suite general destructiva ni se modificó zapateria_dev.

## Automatizar y verificar la suite (tarea 24, issue #24)

**Fecha de verificación:** 15/12/2026.

### Automatización mediante GitHub Actions

Se incorpora el workflow `.github/workflows/tests.yml`, que ejecuta automáticamente las pruebas en pull requests hacia `develop`, pushes a `develop` y ejecuciones manuales.

El entorno utiliza:

- Ubuntu y Python 3.12.
- PostgreSQL 18 mediante un contenedor exclusivo de pruebas.
- Redis 8 mediante un contenedor independiente.
- Las mismas dependencias de `requirements.txt` utilizadas localmente.
- Una clave JWT temporal generada durante la ejecución y enmascarada en los logs.
- La base de datos `zapateria_test`, sin utilizar `zapateria_dev`.

### Correcciones de infraestructura

Durante la primera ejecución automática se detectaron dos problemas:

1. La limpieza entre pruebas eliminaba el registro de `cache_catalogo_revision`, necesario para los triggers de invalidación del catálogo.
2. Las fixtures de `test_usuarios_postgres.py` recreaban la base de pruebas cargando únicamente la tabla de usuarios, interfiriendo con el resto de la suite.

Se corrigió la limpieza para conservar la tabla de revisión del catálogo y se centralizó la preparación de la base de datos en `app/tests/conftest.py`.

Se añadió una comprobación de existencia de la tabla `variantes` para detectar problemas de inicialización del esquema.

Las pruebas originales y las reglas de negocio se mantienen.

### Comandos de ejecución local

Ejecutar desde la raíz del repositorio, con el entorno virtual activado y PostgreSQL y Redis disponibles.

```bash
python -m pip install -r requirements.txt
python -m pip check
```

Suite general:

```bash
CACHE_ENABLED=False RUN_HTTP_POSTGRES=0 RUN_REDIS_TESTS=0 python -m pytest app/tests -q -rs
```

Integración PostgreSQL:

```bash
CACHE_ENABLED=False RUN_HTTP_POSTGRES=1 python -m unittest discover -s app/tests -t . -p 'test_*postgres.py' -v
```

Integración Redis:

```bash
RUN_REDIS_TESTS=1 CACHE_TEST_REDIS_URL=redis://127.0.0.1:6379/0 python -m unittest app.tests.test_cache_redis -v
```

Ejecutar las suites secuencialmente, sin compartir la base de pruebas con otras ejecuciones simultáneas.

### Resultados verificados

| Suite | Pruebas superadas en CI | Tiempo local | Tiempo en CI |
|---|---:|---:|---:|
| General | 338 | 9,58 s | 16,02 s |
| PostgreSQL | 126 | 9,323 s | 14,746 s |
| Redis | 6 | 1,489 s | 1,024 s |

Resultado de GitHub Actions:

- 470 pruebas superadas.
- 11 subpruebas superadas en pytest.
- 0 fallos.
- Duración total del workflow: 1 minuto y 18 segundos.

Las 132 pruebas omitidas en la ejecución general corresponden a las integraciones ejecutadas posteriormente.

### Seguridad y observaciones

La clave JWT temporal aparece enmascarada como `***` en los logs comprobados. Los servicios de integración son temporales y exclusivos del entorno de CI.

Se observa una advertencia de obsolescencia relacionada con `httpx` y `TestClient`, que no impide completar la suite.

No se modifican los contratos HTTP ni los endpoints de Swagger en esta tarea.

### Referencias

- Issue: #24.
- Pull request: #91.
- Workflow: `.github/workflows/tests.yml`.
- Commit de corrección: `bb7d1d6`.

Ejecución automática del pull request verificada satisfactoriamente. Pendiente de comprobación definitiva tras la integración en `develop`.

## Integración de la automatización con la verificación avanzada (#52)

La tarea 24 del tablero corresponde a la issue #15, integrada mediante PR #91.
Sus resultados anteriores se conservan como historial. Con #52, Actions ejecuta
toda la suite en una única invocación de pytest: RUN_FULL_POSTGRES_TESTS,
RUN_HTTP_POSTGRES y RUN_REDIS_TESTS activados, PostgreSQL y Redis exclusivos
del job. Esto incluye los casos WebSocket y conserva un informe JUnit como artefacto.

Para repetir localmente la suite completa, usar `python scripts/verify_advanced.py`.
Los comandos históricos anteriores a #52 no activan la nueva protección y no
son el procedimiento vigente. No activar manualmente la opción de suite completa
sobre una base de pruebas compartida.

Resolución del solapamiento con Valentina: se conserva su diagnóstico de ausencia
de variantes y hide_parameters; se mantiene la lista explícita de tablas de negocio,
la revisión técnica de caché, la dependencia del esquema compartido y la protección
previa a la recreación de la base. El cierre WebSocket evita que la cancelación
interrumpa la limpieza de tareas.
