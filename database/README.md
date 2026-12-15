# Base de datos de la zapatería

## Requisitos y archivos

- PostgreSQL 18 y pgAdmin o el cliente `psql`.
- `001_esquema.sql`: cinco tablas, relaciones, restricciones, índices y SKU automático.
- `002_datos_ejemplo.sql`: dos clientes ficticios, tres modelos y seis variantes.
- `003_pruebas_restricciones.sql`: pruebas repetibles sobre los datos iniciales; revierte sus inserciones y actualizaciones.

El modelo y su diccionario están en [docs/modelo-datos](../docs/modelo-datos/README.md). Los scripts son de inicialización, no migraciones: se ejecutan una sola vez en una base vacía. No contienen `DROP` ni deben usarse para reinicializar una base con trabajo previo.

## Crear el entorno local con pgAdmin

1. Conectar al servidor local con el usuario de desarrollo.
2. En Databases, seleccionar Create → Database y crear `zapateria_dev`. Si ya existe, comprobar su contenido; no borrarla ni volver a cargar los ejemplos.
3. Seleccionar esa base y abrir Tools → Query Tool. Verificar el nombre de la base en la conexión.
4. Abrir `001_esquema.sql` y ejecutar el archivo completo. Debe terminar en `COMMIT` sin errores.
5. Abrir `002_datos_ejemplo.sql` y ejecutar el archivo completo una sola vez. Su consulta final devuelve las seis variantes y los SKU.
6. Ejecutar el recuento siguiente para comprobar el resultado.

Las contraseñas se introducen en el cliente de conexión: no se guardan en estos scripts ni se publican en el repositorio. Cada integrante crea su propia base; GitHub comparte el esquema, no los datos del servidor local.

```sql
SELECT 'clientes' AS tabla, COUNT(*) AS registros FROM clientes
UNION ALL SELECT 'productos', COUNT(*) FROM productos
UNION ALL SELECT 'variantes', COUNT(*) FROM variantes
UNION ALL SELECT 'pedidos', COUNT(*) FROM pedidos
UNION ALL SELECT 'detalles_pedido', COUNT(*) FROM detalles_pedido;
```

Resultado inicial: clientes 2; productos 3; variantes 6; pedidos 0; detalles_pedido 0. Los identificadores pueden tener saltos tras pruebas o errores: no se exige que sean consecutivos.

## Alternativa con psql

Desde la carpeta `database`, con `psql` disponible en PATH:

```text
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d zapateria_dev -f 001_esquema.sql
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d zapateria_dev -f 002_datos_ejemplo.sql
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d zapateria_dev -f 003_pruebas_restricciones.sql
```

`-X` ignora personalizaciones de psql; `ON_ERROR_STOP` detiene el archivo ante un error no controlado; `-d` selecciona la base y `-f` el archivo. En Windows, si psql no está en PATH, puede abrirse SQL Shell o utilizarse su ruta de instalación. La creación de la base es un paso separado.

## Conectar la API a PostgreSQL

La aplicación utiliza SQLAlchemy y psycopg para
establecer la conexión con PostgreSQL.

La configuración se gestiona mediante Pydantic Settings
en `app/config/settings.py`.

### Crear el archivo de configuración

Desde la raíz del proyecto, comprobar si existe un
archivo `.env`. Si ya existe, conservarlo y revisar
sus valores.

Si no existe, crearlo en la raíz del proyecto,
junto a `requirements.txt` y `README.md`.

### Variables de entorno

Ejemplo de configuración con valores ficticios:

```dotenv
APP_NAME=Vico
APP_ENV=development
DEBUG=True

DB_HOST=localhost
DB_PORT=5432
DB_NAME=zapateria_dev
DB_USER=postgres
DB_PASSWORD=mi_password_local
```

| Variable | Descripción |
| --- | --- |
| APP_NAME | Nombre de la aplicación |
| APP_ENV | Entorno de ejecución |
| DEBUG | Modo de depuración |
| DB_HOST | Servidor de PostgreSQL |
| DB_PORT | Puerto de conexión |
| DB_NAME | Nombre de la base de datos |
| DB_USER | Usuario de PostgreSQL |
| DB_PASSWORD | Contraseña local del usuario |

Cada integrante debe sustituir los valores ficticios
por los correspondientes a su instalación.

El archivo `.env` no debe subirse al repositorio.

Para comprobar que Git lo ignora:

```bash
git check-ignore .env
```

Resultado comprobado:

```text
.env
```

### Comprobar la conexión desde Python

Con PostgreSQL iniciado, el entorno virtual activado
y desde la raíz del proyecto, ejecutar:

```bash
python -c "from sqlalchemy import create_engine, text; from app.config.settings import settings; engine = create_engine(settings.DATABASE_URL); conn = engine.connect(); print('Base conectada:', conn.execute(text('SELECT current_database()')).scalar()); conn.close(); engine.dispose()"
```

Resultado comprobado el 14/12/2026:

```text
Base conectada: zapateria_dev
```

Esta comprobación confirma que la aplicación puede
conectarse a la base de desarrollo mediante su
configuración real.

La consulta es de solo lectura y no muestra
las credenciales ni modifica los datos.

### Base de datos de pruebas

Las pruebas automatizadas utilizan una base
independiente llamada `zapateria_test`.

No es necesario cambiar `DB_NAME` en el archivo
`.env` para ejecutar las pruebas.

La preparación y las medidas de aislamiento se
describen en la siguiente guía:

[Cómo ejecutar las pruebas](../docs/pruebas.md).

## Modelo y reglas

- Clientes: nombre y correo obligatorios, correo único y normalizado; teléfono opcional.
- Productos: nombre obligatorio; marca y descripción opcionales. Precio final en EUR con IVA incluido, positivo y común a todas las variantes. El desglose fiscal requerirá una modificación acordada antes de registrar ventas reales.
- Variantes: producto, talla de 36 a 40 sin medias tallas, color negro/blanco/rojo, stock entero no negativo y activo. No se repite producto+talla+color.
- Pedidos: cliente existente, fecha automática y estado pendiente/completado/cancelado.
- Detalles: una línea por variante en cada pedido; cantidad positiva y precio histórico positivo. El total se calcula, no se almacena duplicado.
- Las claves foráneas usan `ON DELETE RESTRICT`; no se eliminan ventas en cascada. La API usará desactivación o cancelación para conservar el historial.

## SKU automático y límites del catálogo inicial

El trigger genera `SOL-36-NEG`, por ejemplo, al insertar una variante. La aplicación omite el campo SKU en el alta. El mapa actual reconoce Zapatilla Sol, Zapato Terra y Bota Luna, con códigos SOL/TERRA/LUNA, y NEG/BLA/ROJ para colores.

El trigger impide transformar una variante existente cambiando producto, talla, color o SKU. Stock y activo sí pueden cambiar. Para otra combinación se crea otra variante y se desactiva la anterior.

Añadir modelos nuevos requiere acordar su código y ampliar la función mediante una migración. Cambiar el nombre de un modelo puede impedir crear nuevas variantes mientras no se actualice el mapa; los SKU anteriores no se regeneran. El esquema no impone nombres de producto únicos, pero un conflicto de SKU se rechaza.

## Estado de validación

Ejecución local realizada por Iván en pgAdmin; resultados comunicados durante la revisión guiada:

| Comprobación | Resultado comunicado |
|---|---|
| Creación del esquema y carga inicial | Completadas; recuentos 2/3/6/0/0 confirmados |
| Stock negativo | Rechazado; stock original conservado |
| Talla 41 y color azul | Rechazados |
| Correo duplicado | Rechazado |
| Pedido con cliente inexistente | Rechazado |
| Precio cero | Rechazado |
| Teléfono omitido | Aceptado; cliente de prueba descartado |
| Variante duplicada | Rechazada por la clave única del SKU en la ejecución completa de 003 |

Iván ha ejecutado el archivo `003_pruebas_restricciones.sql` completo en pgAdmin y ha comunicado sus ocho mensajes de prueba correcta y el `ROLLBACK` final. La variante duplicada fue rechazada por `variantes_sku_key`: se ha comprobado la unicidad del SKU generado, sin aislar de forma independiente la restricción compuesta `uq_variante`. Estas son pruebas del esquema; no constituyen una suite de integración de la API.

Las pruebas revierten las filas y los stocks, pero las secuencias de identidad pueden avanzar. Ejecutarlas solo en una base de desarrollo, sin escrituras concurrentes del equipo.

## Integración con la API

La aplicación dispone de endpoints para gestionar
clientes, modelos, variantes, existencias y pedidos.

La lógica de negocio complementa las restricciones
del esquema PostgreSQL.

La creación de pedidos valida el cliente, el estado
del catálogo y la disponibilidad de stock.

El precio de venta se conserva en los detalles
del pedido para mantener el historial.

La API permite desactivar y reactivar modelos
sin eliminar sus registros históricos.

El cambio de nombre de un modelo existente se
rechaza para proteger su identidad y la coherencia
de la generación automática de SKU.

## Verificación de la integración

Comprobaciones realizadas el 14/12/2026:

| Comprobación | Resultado |
| --- | --- |
| Conexión a PostgreSQL desde SQLAlchemy | Correcta |
| Base de desarrollo seleccionada | zapateria_dev |
| GET /health desde Swagger | HTTP 200 |
| Consulta filtrada de variantes | HTTP 200 |
| Pruebas automatizadas superadas | 237 |
| Pruebas omitidas | 87 |
| Subpruebas superadas | 11 |
| Pruebas fallidas | 0 |

Las pruebas omitidas no se consideran verificadas.

Para consultar las instrucciones de arranque:

[README principal](../README.md).

Para ejecutar las pruebas:

Estos recorridos se implementarán y probarán después. No hay todavía endpoints funcionales, tests de API ni conexión de la aplicación a PostgreSQL verificados.

## Caché opcional: revisión técnica del catálogo

El script incremental `006_cache_catalogo.sql` se aplica una sola vez cuando se
quiera activar Redis. Añade una tabla técnica y triggers transaccionales; no
elimina ni modifica filas de clientes, catálogo o pedidos. No ejecutar 001
otra vez sobre una base existente. Con CACHE_ENABLED=false no es necesario
para arrancar la API. Instalación, funcionamiento y pruebas: [docs/cache.md](../docs/cache.md).
