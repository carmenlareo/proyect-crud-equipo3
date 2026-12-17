# Caché opcional del catálogo — Equipo 3 (#50)

## Qué hace

Redis comparte respuestas JSON del catálogo entre procesos de la API. Se aplica
a `GET /productos/`, `GET /productos/{id}`, `GET /variantes/`,
`GET /variantes/{id}` y `GET /variantes/sku/{sku}`. Conserva los filtros y la
paginación existentes. El catálogo es público según la matriz de `permisos.md`;
no se cachean cuentas, clientes, tokens, pedidos ni CSV.

La caché está desactivada por defecto. PostgreSQL decide siempre precios,
existencias y permisos. Crear o cancelar pedidos no utiliza stock guardado en Redis.

## Arquitectura y elección

| Componente | Elección | Alternativa y motivo de descarte |
|---|---|---|
| Fuente de datos | PostgreSQL existente | Redis no sustituye transacciones ni restricciones |
| Caché compartida | Redis y redis-py 8.2.0, ya preparados en #85 | Memoria del proceso no comparte datos entre trabajadores |
| Coherencia | Revisión transaccional PostgreSQL + claves versionadas | Solo TTL o DELETE tras commit pueden devolver datos antiguos después de un fallo de invalidación |
| Caducidad | SET con EX y TTL configurable | No conservar claves antiguas indefinidamente |

La revisión es una pequeña tabla técnica, no una nueva entidad del negocio.
Cada base/esquema tiene un UUID de identidad (`incarnation`) y un contador.
Los triggers de productos y variantes cambian el contador al terminar la
transacción; el cambio solo es visible para otras conexiones tras commit.
Un rollback conserva la revisión anterior. Se difiere la actualización para
no tomar el bloqueo del contador mientras quedan filas de negocio por bloquear.

Las claves incluyen identidad, revisión, recurso, ámbito público, filtros y
paginación; los parámetros se ordenan y se resumen con SHA-256. No incluyen
literalmente credenciales ni datos personales. Una base de tests no comparte
respuestas con desarrollo aunque se use el mismo Redis.

Si Redis no permite borrar claves, las antiguas siguen existiendo hasta su TTL,
pero las consultas nuevas usan otra revisión y ya no pueden encontrarlas. No
hay que recorrer Redis ni ejecutar FLUSHDB/FLUSHALL. También se cubren cambios
SQL directos de producto/variante y TRUNCATE; no deshabilitar los triggers.

Esto invalida precio, marca, estado, variante, existencias, compras y cancelaciones
sin duplicar llamadas de invalidación en cada servicio. Completar un pedido no
modifica el catálogo y no requiere invalidarlo. La repetición de una cancelación
no devuelve stock otra vez. Una lectura simultánea con una escritura puede
observar el estado anterior si leyó la revisión antes del commit; una lectura
iniciada después del commit ve la revisión nueva.

## Instalación y activación

1. Instalar `requirements.txt` dentro del entorno Python 3.12 del proyecto.
2. Preparar la base y las migraciones de usuarios de la entrega de permisos.
3. Aplicar **una sola vez** `database/006_cache_catalogo.sql` a la base elegida.
   En pgAdmin: seleccionar la base, abrir Query Tool, abrir ese archivo y ejecutar.
   No ejecutar 001 de nuevo sobre tablas existentes. 006 crea una tabla técnica,
   una función y triggers; no elimina ni cambia filas del negocio. La cuenta de
   la aplicación necesita SELECT/UPDATE en la revisión además de sus permisos
   normales. El arranque de FastAPI no aplica migraciones automáticamente.
4. Arrancar un Redis local o usar el servicio acordado; no publicar su puerto
   sin control de acceso. Para prueba local temporal:

   ```bash
   docker run --rm --name equipo3-redis-pruebas -d -p 127.0.0.1:6390:6379 redis:8.10-alpine
   ```

5. Añadir al `.env` local los valores de `docs/cache.env.example` y cambiar
   `CACHE_ENABLED=true` solo cuando el paso 3 esté preparado. Para el contenedor
   anterior: `CACHE_REDIS_URL=redis://127.0.0.1:6390/0`.
6. Reiniciar FastAPI mediante el comando habitual. Con caché activada, el arranque
   comprueba que existe la revisión; si falta 006, falla en vez de servir una
   caché sin protección. Con caché desactivada no consulta esa tabla.

No publicar `.env`. Mantener `rediss://` y credenciales privadas cuando el servicio
remoto lo requiera. Cambiar parámetros exige reiniciar el proceso. Desactivar
mediante `CACHE_ENABLED=false` conserva el comportamiento de consulta directa.
Los triggers instalados siguen manteniendo la revisión aunque Redis esté desactivado.

## Configuración

| Variable | Por defecto | Función |
|---|---|---|
| CACHE_ENABLED | false | Activar consultas cacheadas |
| CACHE_REDIS_URL | redis://127.0.0.1:6379/0 | Conexión privada; SecretStr |
| CACHE_NAMESPACE | equipo3:cache:v1 | Separar aplicaciones/entornos |
| CACHE_TTL_SECONDS | 60 | Caducidad, 1–86400 segundos |
| CACHE_CONNECT_TIMEOUT | 0.5 | Límite de conexión, hasta 5 segundos |
| CACHE_SOCKET_TIMEOUT | 1.0 | Límite de lectura/escritura, hasta 5 segundos |
| CACHE_MAX_CONNECTIONS | 5 | Tamaño máximo del pool, hasta 20 |

No se reintentan automáticamente las operaciones Redis. El cierre de la API
cierra el cliente y el pool. Los mensajes de fallo no incluyen URL, claves,
contenidos ni excepciones privadas. Una entrada con JSON o esquema inválido se
descarta y se vuelve a consultar PostgreSQL; errores del origen no se cachean.

## Flujo y fallos

1. Validar parámetros y permisos de la ruta.
2. Si la caché está desactivada, consultar normalmente.
3. Leer identidad y revisión confirmadas en PostgreSQL.
4. Buscar la clave de esa revisión y esos parámetros.
5. Si hay una respuesta válida, devolverla; si no, consultar, validar y guardar JSON.
6. Si Redis falla, consultar PostgreSQL y continuar aunque no se pueda guardar.

Una caída de PostgreSQL sigue siendo un error de la API: la caché no permite
saltarse la consulta de revisión ni los controles del negocio. Una avería de
Redis puede añadir la espera limitada de lectura y escritura; no se garantiza
la misma latencia que con Redis disponible.

## Pruebas y medida observada

Unitarias, sin cargar fixtures que borran bases:

```bash
python -m pytest --noconftest -p no:cacheprovider -q app/tests/test_cache.py app/tests/test_catalog_cache.py
```

Integración optativa, con variables locales privadas y `RUN_HTTP_POSTGRES=1`:

```bash
python -m unittest app.tests.test_catalog_cache_postgres -v
```

Para Redis real, activar además `RUN_REDIS_TESTS=1` y definir
`CACHE_TEST_REDIS_URL=redis://127.0.0.1:6390/0` en la terminal:

```bash
python -m unittest app.tests.test_cache_redis app.tests.test_catalog_cache_postgres -v
```

La infraestructura crea un esquema aleatorio exclusivo dentro de zapateria_test,
aplica 001/004/005/006 y solo elimina su propio esquema. Las pruebas Redis usan
un namespace aleatorio y solo eliminan sus claves. No ejecutar junto a la suite
general que recrea zapateria_test. No se toca zapateria_dev. Al terminar el
ejemplo temporal: `docker stop equipo3-redis-pruebas`.

Se comprueban aciertos, filtros/paginación, TTL, esquemas corruptos, 404 cacheado
seguido de alta, rollback, error de commit, cambios de precio/estado/stock,
pedidos, cancelación idempotente, caída, recuperación y claves antiguas que no
pueden borrarse. La regresión incluye concurrencia de pedidos y stock con 006.

Medición reproducible de dos GET /productos/ iguales, capturando SQL con eventos
de SQLAlchemy y sin consulta de autenticación porque el catálogo es público:

| Medida | Sin caché | Primera lectura + acierto |
|---|---:|---:|
| SELECT del catálogo | 2 | 1 |
| SELECT de revisión | 0 | 2 |
| SELECT totales | 2 | 3 |

Se reduce trabajo repetido de la consulta del catálogo, pero no el total de
viajes SQL de este listado sencillo. No se ha medido una mejora de latencia ni
de capacidad y no se afirma que exista. Para catálogos pequeños puede convenir
dejar la caché desactivada. Reconsiderar el contador global y su contención si
crece mucho la frecuencia de escrituras: cada cambio invalida todo el catálogo.

Validación local de la entrega: 225 pruebas unitarias/regresión y 11 subpruebas;
97 ejecuciones PostgreSQL con doble de Redis; 20 ejecuciones con Redis real
(6 de infraestructura y 14 HTTP/PostgreSQL, incluida una prueba adicional por separado), incluidas comprobaciones base
heredadas. Servidor Redis 8.10.3, redis-py 8.2.0 y Python 3.12.10. Imagen verificada:
`redis@sha256:7958cfbb9d152f87dadfbc89f1b0b15938f0b81ff8982feb327476f4911935c3`.

## Archivos

- `app/config/cache.py`: configuración validada.
- `app/services/cache.py`: cliente JSON, TTL, errores y recursos.
- `app/services/catalog_cache.py`: lectura con revisión y validación de respuesta.
- `app/api/routers/producto.py`, `variante.py`: consultas integradas.
- `app/main.py`: inicio y cierre del cliente; comprobación de revisión si se activa.
- `database/006_cache_catalogo.sql`: invalidación transaccional.
- `app/tests/test_cache*.py`, `test_catalog_cache*.py`: comprobaciones.

Referencia del mecanismo PostgreSQL:
[CREATE TRIGGER y triggers diferidos](https://www.postgresql.org/docs/18/sql-createtrigger.html).
