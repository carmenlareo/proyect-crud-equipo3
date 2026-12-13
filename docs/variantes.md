# Crear variantes con SKU automático (#34)

Una variante identifica un modelo, una talla y un color. Cada combinación es
única y tiene sus propias existencias. El precio pertenece al producto, no a
la variante: las tallas y colores de un mismo modelo comparten su precio.

## Petición y respuesta

`POST /variantes/` recibe:

```json
{
  "producto_id": 1,
  "talla": "38",
  "color": "negro",
  "stock": 5
}
```

El producto debe existir. Las tallas válidas son las cadenas `36`, `37`, `38`,
`39` y `40`; los colores son `negro`, `blanco` y `rojo`. Stock es un entero
no negativo y vale 0 cuando se omite. Se rechazan decimales (incluido 2.0),
booleanos y cadenas como `"2"`. `activo` es opcional, con valor inicial true.

No se aceptan SKU manual, ID, precio u otros campos adicionales. Por ejemplo,
si el producto 1 corresponde a Zapatilla Sol y la combinación aún no existe,
una respuesta 201 será similar a:

```json
{
  "id": 1,
  "producto_id": 1,
  "sku": "SOL-38-NEG",
  "talla": "38",
  "color": "negro",
  "stock": 5,
  "activo": true
}
```

Los IDs son ilustrativos y dependen de la base. No ejecutar esta petición en
desarrollo solo para repetir las pruebas: utilizar el entorno aislado descrito abajo.

## Quién genera el SKU

El trigger `trg_sku_variante` y la función `asignar_sku_variante()` ya existen
en `database/001_esquema.sql`. PostgreSQL genera el valor antes del INSERT.
El servicio omite el atributo SKU y el modelo SQLAlchemy lo declara con
`server_default=FetchedValue()`. Esta marca informa al ORM: no crea una
migración ni un DEFAULT SQL. No se recrean tablas ni triggers al arrancar.

| Modelo | Prefijo |
|---|---|
| Zapatilla Sol | SOL |
| Zapato Terra | TERRA |
| Bota Luna | LUNA |

| Color | Sufijo |
|---|---|
| negro | NEG |
| blanco | BLA |
| rojo | ROJ |

Ejemplos: `SOL-36-NEG`, `TERRA-38-BLA` y `LUNA-40-ROJ`.
El catálogo admitido por el trigger es el acordado en el esquema; ampliar o
renombrar modelos requiere revisar expresamente ese contrato, fuera de #34.

## Errores

- 404: el producto indicado no existe.
- 409: la combinación producto+talla+color o su SKU ya existe. El intento
  fallido no añade una fila ni modifica el stock existente.
- 422: talla/color inválidos, stock inválido, SKU manual o campos adicionales.
- 500: fallo interno no clasificado; respuesta genérica sin detalles privados.

Las restricciones PostgreSQL son la protección final frente a duplicados;
no se sustituyen por una consulta previa susceptible a carreras. El servicio
conserva rollback ante errores y la dependencia cierra siempre la sesión.
Las reglas de reposición y concurrencia de stock pertenecen a #36.

## Comprobaciones automáticas

Desde la raíz, en Git Bash con el entorno virtual instalado:

```bash
.venv/Scripts/python.exe -m pytest --noconftest app/tests/test_variante_create.py -q
RUN_HTTP_POSTGRES=1 .venv/Scripts/python.exe -m unittest app.tests.test_variantes_postgres -v
```

El primer comando no necesita PostgreSQL. `--noconftest` evita cargar la fixture
general que recrea zapateria_test. El segundo reutiliza la infraestructura
aislada de `test_http_postgres.py`: permite solo PostgreSQL local, usa un
esquema aleatorio dentro de zapateria_test y elimina únicamente ese esquema
al terminar. Puede crear esa base si no existe; no borra bases ni limpia
tablas existentes. No ejecutarlo en paralelo con la suite general.

Se comprueba que el SQL de inserción omita SKU, que la respuesta recupere el
valor del trigger y que un SKU manual no provoque inserción. La matriz recorre
los tres modelos, cinco tallas y tres colores: 45 variantes, 45 SKU distintos
y 225 unidades totales. El intento duplicado mantiene esos totales. Se incluyen
además los casos heredados de errores HTTP de #18.

## Archivos

- `app/schemas/variante.py`: validación de la petición.
- `app/modelos/variante.py`: marca del valor generado por PostgreSQL.
- `app/services/variante_service.py`: inserción sin SKU manual.
- `app/api/routers/variante.py`: contrato y documentación del endpoint.
- `app/tests/test_variante_create.py`: validación y rechazos sin PostgreSQL.
- `app/tests/test_variantes_postgres.py`: generación real y matriz de combinaciones.


## Consultar, desactivar y reactivar (#35)

| Petición | Resultado |
|---|---|
| `GET /variantes/{id}` | Una variante, activa o inactiva; 404 si no existe. |
| `GET /variantes/sku/SOL-38-NEG` | Coincidencia exacta, sensible a mayúsculas; 404 si no existe. |
| `GET /variantes/` | Todas, incluidas las inactivas. |
| `GET /variantes/?activo=true` | Solo activas. |
| `GET /variantes/?activo=false` | Solo inactivas. |
| `PATCH /variantes/{id}` con `{"activo": false}` | Desactiva sin borrar. |
| `PATCH /variantes/{id}` con `{"activo": true}` | Reactiva el mismo registro. |

El listado sigue admitiendo `producto_id`, `skip` (desde 0) y `limit` (1–200).
Orden estable por ID ascendente. Los filtros se combinan con AND y se aplican
antes de paginar. Se conserva `solo_activas=true` por compatibilidad;
combinarlo con `activo=false` devuelve 422 por contradicción. Una lista sin
coincidencias devuelve 200 con `[]`. No cambia el formato de respuesta existente.

Activar/desactivar cambia únicamente `activo`: conserva ID, producto, talla,
color, SKU, stock y pedidos históricos. Repetir el mismo estado devuelve 200
con ese estado. Una variante inactiva sigue siendo consultable por ID y SKU.
No se añade DELETE ni se elimina ninguna venta. El filtro de disponibilidad
del catálogo se describe en el apartado de la tarea #32. La validación
definitiva de disponibilidad para crear pedidos pertenece al contrato
de pedidos.

PATCH admite únicamente `activo` (booleano JSON real). Los campos omitidos
se conservan. Se rechazan `null` explícitos y campos adicionales, incluido
`stock` y la identidad del zapato, con 422 antes de escribir. `{}` mantiene
el registro y devuelve 200. Un ID inexistente con cuerpo válido devuelve 404.
Para modificar existencias, utilizar las operaciones de #36 descritas abajo.
No se cambia el esquema SQL.

### Pruebas de #35

```bash
.venv/Scripts/python.exe -m pytest --noconftest app/tests/test_variante_lifecycle.py -q
RUN_HTTP_POSTGRES=1 .venv/Scripts/python.exe -m unittest app.tests.test_variante_lifecycle_postgres -v
```

El primer comando valida rechazos antes de acceder a la base y filtros
contradictorios. El segundo utiliza el esquema temporal aislado descrito arriba:
comprueba ID/SKU, inexistentes, filtros combinados, paginación, bajas y altas
repetidas, identidad/stock e historial sin cambios y rechazo de mutaciones
inválidas. Inserta una venta ficticia directamente en el esquema de pruebas
para comprobar su conservación, sin depender de la creación HTTP de pedidos.
Incluye también las siete pruebas heredadas de errores HTTP.


## Reposición y ajuste seguro de stock (#36)

Estas operaciones modifican existencias actuales; no crean tablas de movimientos
ni alteran el esquema SQL. Devuelven 200 con la variante completa actualizada.

| Petición | Cuerpo | Con stock inicial 5 |
|---|---|---|
| `POST /variantes/1/stock/reposiciones` | `{"cantidad": 3}` | Resultado 8. |
| `POST /variantes/1/stock/ajustes` | `{"cantidad": -2}` | Resultado 3. |
| `POST /variantes/1/stock/ajustes` | `{"cantidad": 2}` | Resultado 7. |
| `POST /variantes/1/stock/ajustes` | `{"cantidad": -6}` | 409; conserva 5. |

Cada ejemplo parte de 5, de forma independiente. `cantidad` siempre es una
diferencia, nunca el valor final. Para corregir de 5 a 3 se envía -2.
Los IDs son ilustrativos. No repetir ejemplos sobre datos reales sin intención
de modificarlos. Las operaciones no son idempotentes: repetir una petición
válida vuelve a aplicar la cantidad; no se implementa una clave de idempotencia.

### Validación y respuestas

- Reposición: entero positivo entre 1 y 2147483647.
- Ajuste: entero distinto de cero entre -2147483647 y 2147483647.
- No se aceptan texto, booleanos, decimales (incluido 2.0), null, campos
  adicionales ni cantidades omitidas. Error 422 antes de escribir.
- El resultado debe estar entre 0 y 2147483647 (INTEGER de PostgreSQL).
  Stock insuficiente o desbordamiento: 409 con rollback.
- Variante inexistente con cuerpo válido: 404.
- Un error de base de datos provoca rollback y usa el manejador central
  de errores; no se devuelve éxito si falla el commit.
- Se permite gestionar existencias de una variante inactiva, sin activarla.
- La creación conserva su stock inicial, ahora limitado al rango INTEGER.

### Cierre de la actualización directa de stock

`PATCH /variantes/{id}` admite únicamente `activo`: enviar `stock`, incluso 0,
devuelve 422. Esto cambia expresamente el contrato anterior de actualización
de stock absoluto. Los clientes que lo utilizaran deben pasar a los POST
anteriores. El listado y la respuesta mantienen su formato. No se toca el
stock existente al arrancar, migrar código o consultar.

### Cómo se evita perder cambios simultáneos

El servicio carga la variante con `SELECT ... FOR UPDATE`, manteniendo un
bloqueo de esa fila hasta commit o rollback. Una segunda operación sobre esa
variante espera, lee el valor actualizado y calcula desde él. El bloqueo no
abarca todas las variantes. Se refresca la identidad ORM con populate_existing
para evitar un stock obsoleto si la sesión ya había cargado la variante.

Tras validar el resultado se hace flush, se captura la respuesta de esa
operación y se confirma. Ante cualquier excepción se revierte. No se vuelve
a consultar después de liberar el bloqueo: otra operación posterior podría
haber cambiado el stock. El stock consultado posteriormente sí puede diferir
de la respuesta de una operación anterior si ha habido más movimientos.

Los servicios actuales de pedidos también bloquean variantes; este trabajo
verifica la concurrencia entre reposiciones y ajustes. Las pruebas completas
de pedidos corresponden a sus historias. Una escritura externa que no respete
este contrato no queda cubierta por estas garantías de la API.

### Ejecución de pruebas de #36

```bash
.venv/Scripts/python.exe -m pytest --noconftest -p no:cacheprovider app/tests/test_stock.py app/tests/test_variante_lifecycle.py app/tests/test_variante_create.py app/tests/test_http_errors.py app/tests/test_logger.py -q
RUN_HTTP_POSTGRES=1 .venv/Scripts/python.exe -m unittest app.tests.test_stock_postgres app.tests.test_variante_lifecycle_postgres app.tests.test_variantes_postgres -q
```

No se carga conftest.py ni se limpia public o zapateria_dev. Se reutilizan
esquemas temporales de zapateria_test con borrado exclusivo al terminar.
No ejecutar junto a la suite general que recrea zapateria_test.

Además de validación, límites y rollback, se verifica conservación de identidad,
estado e historial, bloqueo del PATCH absoluto y operaciones repetidas.
Las pruebas concurrentes abren dos peticiones con sesiones distintas, mantienen
la fila bloqueada y comprueban en pg_stat_activity que ambas esperan realmente
antes de liberarla. Se prueban dos reposiciones, dos decrementos sin stock para
ambos y una reposición junto a un ajuste. Las esperas tienen límites de tiempo.


## Consultar y paginar catálogo (#32)

El catálogo permite consultar modelos de calzado y sus variantes
mediante los endpoints existentes, sin duplicar rutas ni modificar
el formato de respuesta.

### Endpoints de consulta

| Petición | Resultado |
|---|---|
| `GET /productos/` | Listado de modelos. |
| `GET /productos/{id}` | Consulta de un modelo por ID. |
| `GET /variantes/` | Listado de variantes. |
| `GET /variantes/{id}` | Consulta de una variante por ID. |
| `GET /variantes/sku/{sku}` | Consulta de una variante por SKU. |

### Filtros del catálogo

| Parámetro | Descripción |
|---|---|
| `producto_id` | Filtra variantes por modelo. |
| `talla` | Valores permitidos: 36, 37, 38, 39 y 40. |
| `color` | Valores permitidos: negro, blanco y rojo. |
| `disponible` | Filtra por disponibilidad. |
| `activo` | Filtra variantes por estado. |
| `solo_activas` | Conserva la compatibilidad anterior. |

El listado de productos conserva el filtro `solo_activos`.

Los filtros de variantes pueden combinarse y se aplican antes
de la paginación.

### Disponibilidad

Una variante se considera disponible cuando se cumplen
simultáneamente las siguientes condiciones:

- El producto asociado está activo.
- La variante está activa.
- El stock es mayor que cero.

`disponible=true` devuelve las variantes disponibles.
`disponible=false` devuelve las variantes que no cumplen
alguna de estas condiciones.

Si se omite el parámetro, no se filtra por disponibilidad.

La disponibilidad consultada no garantiza una venta posterior.
El servicio de pedidos valida nuevamente el estado y las
existencias al realizar la operación.

### Paginación y orden estable

Se mantiene el contrato de paginación utilizado en clientes,
productos y variantes:

| Parámetro | Valor por defecto | Restricción |
|---|---|---|
| `skip` | 0 | Mayor o igual a 0. |
| `limit` | 100 | Entre 1 y 200. |

Los resultados se ordenan por ID ascendente.
La respuesta mantiene el formato de lista JSON.
Si no existen coincidencias, devuelve HTTP 200 con `[]`.

### Ejemplos de consulta

- `GET /productos/?skip=0&limit=2`
- `GET /variantes/?producto_id=1`
- `GET /variantes/?talla=38&color=negro`
- `GET /variantes/?disponible=true`
- `GET /variantes/?color=negro&skip=1&limit=1`

Los IDs utilizados en los ejemplos son ilustrativos.

### Precio y stock

El precio pertenece al modelo y es común a todas sus variantes.
Puede consultarse mediante el producto asociado a `producto_id`.

Cada variante conserva su propio stock, talla, color y SKU.
No se duplica el precio en la respuesta de variantes ni se
modifica el esquema de la base de datos.

### Respuestas HTTP

- 200: consulta realizada correctamente.
- 404: modelo o variante inexistente en una consulta individual.
- 422: parámetros inválidos o filtros contradictorios.
