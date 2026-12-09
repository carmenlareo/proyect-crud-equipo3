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
No se añade DELETE ni se elimina ninguna venta. La disponibilidad para crear
pedidos pertenece al contrato de pedidos, no a estas consultas.

PATCH admite únicamente `activo` (booleano JSON real) y el campo `stock` ya
existente (entero no negativo, sin coerción de texto/booleanos/decimales).
Los omitidos se conservan. Se rechazan `null` explícitos y campos adicionales,
incluida la identidad del zapato, con 422 antes de escribir. `{}` mantiene
el registro y devuelve 200. Un ID inexistente con cuerpo válido devuelve 404.
La reposición, el ajuste y su concurrencia se desarrollarán en #36; esta tarea
no cambia el esquema SQL ni implementa todavía esas operaciones.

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
