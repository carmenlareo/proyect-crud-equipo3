# Caché Redis: infraestructura preparada de #50

## Qué está disponible

Un servicio Python síncrono que guarda y recupera JSON en Redis con caducidad.
Está desactivado por defecto y no se conecta a ningún endpoint de FastAPI.
No modifica PostgreSQL, permisos, JWT, pedidos ni el catálogo.

Toda la preparación se sigue en #50, tarjeta 28. La infraestructura es la
primera fase de esa tarjeta; siguen pendientes las consultas reales, los permisos,
la invalidación tras commit y la medida de rendimiento.

## Decisión técnica — 9 de diciembre de 2026

Contexto: FastAPI y servicios SQLAlchemy síncronos del Equipo 3, Python 3.12,
catálogo y existencias en PostgreSQL. Se necesita una caché compartida opcional;
no se conoce todavía el tráfico final ni el proveedor de despliegue. Esta
preparación no contrata alojamiento ni cambia el compromiso de nivel medio.

| Componente | Elección | Alternativas consideradas | Motivo y concesión | Coste y revisión futura |
|---|---|---|---|---|
| Caché compartida | Redis | functools.lru_cache o diccionario local; tabla de caché PostgreSQL | Redis comparte datos y TTL entre procesos. La memoria local no se comparte; una tabla exigiría diseñar caducidad/limpieza en la base principal. Redis añade un servicio que mantener. | Prueba local sin contratar recursos. Revisar costes y límites cuando se elija alojamiento. |
| Cliente Python | redis-py 8.2.0 | Implementar el protocolo RESP; otro adaptador | Cliente oficial, compatible con Python 3.12 y probado aquí. Evita mantener protocolo, autenticación, conexiones y TLS propios. | Una dependencia fijada en requirements.txt; revisar versión y compatibilidad al actualizar. |
| Acceso | Síncrono y con tiempos limitados | redis.asyncio | Encaja con los servicios síncronos existentes. Si se usa desde una ruta async futura, revisar el modelo de ejecución para no bloquear el bucle de eventos. | Sin cambios de arquitectura de FastAPI en esta tarea. |
| Configuración | app/config/cache.py | Añadir campos al settings.py compartido | Reduce solapamientos con las tareas de autenticación; lee el mismo .env mediante sus propias variables. | Reconsiderar agrupación al consolidar la configuración del proyecto. |

Fuentes: [conexión con redis-py](https://redis.io/docs/latest/develop/clients/redis-py/connect/)
y [paquete redis](https://pypi.org/project/redis/). La versión instalada y la
compatibilidad se verificaron con Python 3.12 y Redis real; no se midió una mejora
de rendimiento de endpoints, porque aún no usan caché.

## Instalación y configuración

Desde la raíz, con el entorno virtual del proyecto:

```bash
python -m pip install -r requirements.txt
```

`docs/cache.env.example` contiene únicamente valores de ejemplo. Añadirlos al
.env local solo cuando se quiera usar el servicio manualmente; esta tarea no
modifica tu .env. No añadir credenciales al repositorio.

| Variable | Predeterminado | Función |
|---|---|---|
| CACHE_ENABLED | false | No construye el cliente Redis cuando está desactivada. |
| CACHE_REDIS_URL | redis://127.0.0.1:6379/0 | URL privada; admite redis:// y rediss://. |
| CACHE_NAMESPACE | equipo3:cache:v1 | Prefijo propio, hasta 64 caracteres; sin comodines. |
| CACHE_TTL_SECONDS | 60 | Caducidad en segundos, entre 1 y 86400. |
| CACHE_CONNECT_TIMEOUT | 0.5 | Límite de espera de conexión, mayor que 0 y hasta 5 segundos. |
| CACHE_SOCKET_TIMEOUT | 1.0 | Límite de espera de lectura/escritura, mayor que 0 y hasta 5 segundos. |
| CACHE_MAX_CONNECTIONS | 5 | Límite del pool, entre 1 y 20. |

La URL no admite parámetros de consulta ni fragmentos, para que no sobrescriban
los tiempos configurados. Usuario/contraseña, si existen, deben codificarse
correctamente en la URL. SecretStr oculta la URL en repr y la configuración
oculta el input en el texto de errores; no registrar estructuras de errores
crudas, variables de entorno ni valores de credenciales.

Construir el cliente no hace ping ni abre una conexión inmediata. Las conexiones
se abren cuando se usa. No se aplican reintentos automáticos; se limitan las
esperas de socket, no se promete un plazo global para toda una petición HTTP.
rediss:// conserva la validación TLS predeterminada del cliente.

## Uso desde Python

Ejemplo de uso de la infraestructura; no se añade automáticamente a la API:

```python
from app.services.cache import create_cache

cache = create_cache()
try:
    key = cache.key("catalogo", {"color": "negro", "skip": 0, "limit": 10})
    written = cache.set_json(key, {"items": [], "total": 0}, ttl=60)
    entry = cache.get_json(key)
    if entry.hit:
        data = entry.value
    removed = cache.delete(key)
finally:
    cache.close()
```

Sin CACHE_ENABLED=true, written/removed serán false y la lectura indicará
ausencia. No usar la veracidad del contenido como señal de acierto: null, false,
0 y una lista vacía son valores JSON válidos. CacheRead(hit=true, value=None)
es un null guardado; CacheRead(hit=false) indica que no hay un dato utilizable.

El recurso debe ser un identificador simple, por ejemplo catalogo. Los parámetros
se serializan ordenados y se resumen con SHA-256: variar color, filtros o página
produce otra clave; cambiar el orden de las propiedades no. El hash no es una
autorización ni permite almacenar datos privados sin un diseño de permisos.

Los datos deben ser serializables a JSON con claves de texto y números finitos.
Para precios, usar las cadenas decimales que devuelve la API, por ejemplo "49.90";
no se convierte Decimal silenciosamente a float. Datos, claves o TTL inválidos
generan errores de programación/validación antes de escribir, no se ocultan.

## Fallos, borrado y cierre

- Lectura con Redis caído, desactivado o JSON corrupto: hit=false.
- Escritura fallida o caché desactivada: false.
- Eliminación: true si borró una clave; false si no existía, está desactivada o falló.
- ping devuelve false si está desactivada o no responde.
- Tras un fallo se conserva el cliente para permitir recuperación en la siguiente
  operación. close libera sus recursos, es repetible y deja el objeto desactivado.
- Los avisos son textos fijos, sin URL, clave, payload ni detalle de la excepción.
- Solo se elimina una clave explícita del espacio configurado. No se utilizan
  FLUSHDB, FLUSHALL ni borrados por patrón.

Una eliminación fallida no garantiza que un valor antiguo haya desaparecido.
La política para invalidar tras commit y evitar datos obsoletos se implementará
en #50. La compra siempre deberá comprobar stock en PostgreSQL. Esta subtarea
no cachea clientes, pedidos, credenciales ni datos de usuarios.

## Pruebas independientes de PostgreSQL

```bash
python -m pytest --noconftest -p no:cacheprovider app/tests/test_cache.py -q
```

Usar --noconftest para evitar la fixture general que recrea zapateria_test.
Estas pruebas no necesitan PostgreSQL ni Redis. Un doble con reloj controlado
comprueba TTL sin esperas; las excepciones simuladas comprueban recuperación.

Para las pruebas reales, arrancar un Redis propio en un puerto libre del equipo.
Ejemplo Docker con el digest verificado, sin reutilizar servicios de otros proyectos:

```bash
docker run --rm -d --name equipo3-redis-pruebas -p 127.0.0.1:6390:6379 redis@sha256:7958cfbb9d152f87dadfbc89f1b0b15938f0b81ff8982feb327476f4911935c3
```

En Git Bash, desde la raíz:

```bash
RUN_REDIS_TESTS=1 CACHE_TEST_REDIS_URL=redis://127.0.0.1:6390/0 python -m unittest app.tests.test_cache_redis -q
```

En PowerShell:

```powershell
$env:RUN_REDIS_TESTS = "1"
$env:CACHE_TEST_REDIS_URL = "redis://127.0.0.1:6390/0"
try {
    python -m unittest app.tests.test_cache_redis -q
} finally {
    Remove-Item Env:RUN_REDIS_TESTS
    Remove-Item Env:CACHE_TEST_REDIS_URL
}
```

Al terminar, detener únicamente el contenedor creado para esta prueba:

```bash
docker stop equipo3-redis-pruebas
```

Las pruebas exigen URL explícita localhost/127.0.0.1/::1, generan un prefijo
aleatorio y limpian solo sus claves. No limpian toda la base Redis. No usan .env
ni conexiones PostgreSQL. Sin activación explícita, se omiten las pruebas reales.

## Resultado verificado

42 pruebas unitarias y 6 pruebas reales de Redis superadas. Servidor Redis 8.10.3,
imagen redis:8.10-alpine identificada por el digest anterior; cliente redis-py
8.2.0 y Python 3.12. La prueba real comprobó caducidad en el servidor, datos
compartidos entre dos clientes, eliminación selectiva, JSON corrupto y un puerto
sin Redis. El contenedor temporal se detuvo y eliminó al terminar.

## Qué sigue pendiente en #50

Integración con catálogo, claves con filtros reales y ámbito de permisos,
invalidación tras cambios confirmados de producto/precio/stock/pedidos,
comportamiento coherente tras invalidación fallida y medida de consultas.
No activar caché en endpoints hasta acordar ese contrato con las tareas de roles.


## Verificación tras integrar completar y cancelar pedidos

El 11 de diciembre de 2026 se actualizó esta rama por avance directo a develop
en c07cca6, con las entregas #39 y #40 integradas. Se conservaron los siete
archivos locales de la infraestructura.

La selección de pruebas de caché y regresión pasó con 163 pruebas y 11 subpruebas.
Las seis pruebas de Redis real volvieron a pasar contra Redis 8.10.3; el
contenedor temporal se eliminó al terminar. pip check no detectó dependencias
incompatibles. No se activó caché en endpoints ni se modificó zapateria_dev.
