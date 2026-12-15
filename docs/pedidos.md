# Crear pedidos y descontar stock (#37)

`POST /pedidos/` recibe un cliente y una lista no vacía de variantes y cantidades:

```json
{
  "cliente_id": 1,
  "detalles": [
    {"variante_id": 1, "cantidad": 2},
    {"variante_id": 2, "cantidad": 3}
  ]
}
```

Los IDs son ilustrativos. No enviar precio, subtotal, total ni estado: los
determina el servidor. Se rechazan campos adicionales en pedido y detalles.
IDs y cantidades son enteros JSON positivos, sin convertir texto, booleanos
o decimales. Cada cantidad y su suma agrupada no superan 2147483647.

Las variantes repetidas se agrupan sumando cantidades, en lugar de rechazarse.
Se comprueba stock contra la suma. Las líneas se ordenan por ID de variante
para tomar los bloqueos en el mismo orden incluso si dos clientes envían
las variantes al revés. No cambia la identidad de las variantes.

## Transacción y respuesta

El cliente, las variantes y sus productos deben existir y estar activos.
La operación bloquea las filas de variantes con SELECT FOR UPDATE y lee su
stock actualizado. Si falta stock en cualquier línea, rechaza todo el pedido.
Pedido, detalles y descuento se confirman juntos. Cualquier excepción provoca
rollback. No se recrean tablas ni se añaden columnas de importes.

La respuesta se valida después del flush, antes del commit: ya dispone de IDs,
fecha y precios históricos. Solo se devuelve 201 si el commit termina bien.
Se evita una consulta adicional después de confirmar: los datos de respuesta
ya se han cargado y validado dentro de la transacción. El estado inicial es pendiente.

Cada línea copia productos.precio en detalles_pedido.precio_unitario. El precio
lo decide el servidor, no el consumidor. Se calculan con Decimal y dos decimales:

- subtotal de línea = cantidad × precio_unitario histórico;
- total = suma de subtotales.

Los importes se serializan como cadenas decimales, por ejemplo "99.80".
Cambiar después el precio del producto no altera los precios históricos.
Estos campos calculados se incorporan a los schemas compartidos de respuesta;
coordinar con #38 (consultas de pedidos), sin dar por terminada esa tarjeta.

## Errores y reintentos

- 404: cliente o variante inexistente.
- 409: cliente/producto/variante inactivos o stock insuficiente.
- 422: cuerpo inválido, cantidades fuera de rango o campos adicionales.
- 500: error interno, gestionado centralmente sin detalles privados.

No se implementa una clave de idempotencia ni reintentos automáticos. Repetir
un POST que ya tuvo éxito crea otro pedido y vuelve a descontar stock. Si se
pierde la respuesta, no reenviar a ciegas: comprobar primero el pedido registrado.
Una respuesta 404/409/422 no se reintenta sin corregir la causa. Esta tarea no
implementa completar/cancelar; corresponden a #39/#40 tras #38.

## Pruebas aisladas

```bash
.venv/Scripts/python.exe -m pytest --noconftest -p no:cacheprovider app/tests/test_pedido_create.py app/tests/test_http_errors.py app/tests/test_logger.py -q
RUN_HTTP_POSTGRES=1 .venv/Scripts/python.exe -m unittest app.tests.test_pedidos_creacion_postgres -q
```

Se utilizan esquemas temporales en zapateria_test y se borran solo esos esquemas.
No se modifica zapateria_dev ni se carga la fixture general que recrea la base.
No ejecutar simultáneamente con esa suite general.

Se comprueban agrupación, varias líneas, importes históricos, rollback total,
inactivos, límites, fallo de commit y reintentos. La prueba concurrente lanza
dos pedidos con las mismas variantes en orden inverso: verifica que ambos
esperan en PostgreSQL, luego uno confirma y el otro recibe 409, sin sobreventa.


## Completar pedidos pendientes (#39)

```http
PATCH /pedidos/{pedido_id}/estado
```

```json
{"estado": "completado"}
```

| Estado actual | Estado solicitado | Resultado |
|---|---|---|
| pendiente | completado | 200; cambia solo estado. |
| completado | completado | 200; repetición sin efectos adicionales. |
| cancelado | completado | 409; no se modifica. |
| completado | pendiente o cancelado | 409; no se modifica. |
| cancelado | pendiente | 409; no se reabre. |

Un ID inexistente con cuerpo válido devuelve 404. Estados ajenos al enum,
null y campos adicionales devuelven 422. Se mantiene la repetición del estado
actual como operación sin efectos, incluida la petición pendiente sobre pendiente.

Completar conserva el stock ya descontado al crear, las líneas, la fecha,
el cliente y los importes históricos. No exige que el catálogo o el cliente
sigan activos: se completa un pedido existente, no se crea otra venta.

El servicio bloquea la fila del pedido con FOR UPDATE y lee su estado actualizado.
Todos los cambios del endpoint comparten ese bloqueo, incluida la devolución
de stock que ya existía para cancelar, para evitar que una cancelación cambie
un pedido que acaba de completarse. Los estados terminales no se reabren.
Las pruebas completas y los límites de devolución de stock corresponden a #40.

Se prepara la respuesta dentro de la transacción y se confirma antes de devolver
éxito; cualquier excepción provoca rollback. No se modifican tablas ni triggers.

### Pruebas y dependencia

```bash
.venv/Scripts/python.exe -m pytest --noconftest -p no:cacheprovider app/tests/test_pedido_estado.py -q
RUN_HTTP_POSTGRES=1 .venv/Scripts/python.exe -m unittest app.tests.test_pedidos_completar_postgres -q
```

Las pruebas PostgreSQL utilizan exclusivamente esquemas temporales de zapateria_test.
No modifican zapateria_dev ni recrean la base. No ejecutar junto a la suite general
que elimina zapateria_test. Verifican estado, repetición, transiciones inválidas,
conservación de stock/historial, fallo de commit y dos peticiones concurrentes.

La respuesta conserva también el cliente y la variante incorporados por #38.
La dependencia de consultas está integrada; revisar y validar las transiciones
de #39 antes de dar esta tarjeta por terminada.


## Cancelar pedidos y devolver stock (#40)

```http
PATCH /pedidos/{pedido_id}/estado
```

```json
{"estado": "cancelado"}
```

Solo un pedido pendiente puede pasar a cancelado. Se devuelve exactamente la
cantidad de cada detalle a su variante. Repetir cancelado sobre cancelado devuelve
200 sin volver a sumar. Un completado no puede cancelarse y un cancelado no
puede reabrirse ni completarse: 409. Pedido inexistente: 404. Cuerpo inválido: 422.

Se bloquea primero la fila del pedido y después sus variantes por ID ascendente.
El segundo intento concurrente lee el estado confirmado y no repite la devolución.
Los bloqueos de variante coordinan esta operación con reposiciones y pedidos.
Estado y devoluciones se confirman juntos: ante error, rollback de TODO.

El resultado no puede superar 2147483647 unidades; en tal caso devuelve 409 y
mantiene pedido y existencias. Una variante ausente provoca conflicto y rollback,
sin omitir silenciosamente esa devolución. La FK protege normalmente ese caso.

Se conservan cliente, fecha, detalles, cantidades, precio histórico, subtotales
y total. El precio actual del catálogo no se usa para recalcular la venta.
La devolución se permite aunque cliente, producto o variante estén inactivos;
no se reactivan sus registros.

### Coordinación y pruebas

Esta entrega se apoya en #39 y conserva la respuesta de #38 con cliente y
variante. Completar y cancelar comparten el bloqueo de la fila del pedido y
las reglas de estados terminales. Se verifica la compatibilidad entre ambas
operaciones antes de integrar la cancelación.

```bash
python -m pytest --noconftest -p no:cacheprovider app/tests/test_pedidos_cancelar.py -q
RUN_HTTP_POSTGRES=1 python -m unittest app.tests.test_pedidos_cancelar_postgres -q
```

Usar la configuración local únicamente mediante variables de entorno cuando
se trabaje en la carpeta separada; no copiar ni publicar credenciales.
Las pruebas usan esquemas temporales de zapateria_test y eliminan solo esos
esquemas. No ejecutar con la suite general que recrea zapateria_test.

Casos: varias líneas, repetición, inactivos, precio histórico, transición inválida,
límites, rollback tras fallo de commit, dos cancelaciones del mismo pedido,
cancelaciones de pedidos distintos con la misma variante y cancelación junto
a reposición. Se comprueba que las peticiones concurrentes esperan en PostgreSQL.

### Permisos de creación y fichas sin propietario

Un usuario solo puede crear pedidos con una ficha de cliente previamente
vinculada a su cuenta. Indicar un ID de cliente no acredita la propiedad.
Las fichas sin usuario asociado y las fichas ajenas devuelven 403; la operación
no cambia el stock ni crea pedidos ni modifica la vinculación. Los administradores
conservan la gestión de esas fichas. Para usuarios sin ficha vinculada, es
necesaria una revisión administrativa de identidad y asociación: no hay un
endpoint nuevo de vinculación en esta corrección.
