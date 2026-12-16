# Avisos de stock y pedidos por WebSocket — #51

Canal opcional basado en los permisos de #49 y Redis de #50. Se activa mediante
WS_ENABLED y permanece desactivado por defecto. La interfaz web se integra en #54; su uso y comprobaciones están en docs/interfaz.md.

## Qué hace

`/ws/events` mantiene una conexión de avisos con cada usuario autenticado.
Las reposiciones, ajustes, altas de variantes, compras y cancelaciones publican
un aviso de stock después del commit. Crear o cambiar el estado de un pedido
publica un aviso del pedido. Repetir un estado ya aplicado no inventa otro cambio.

Un aviso contiene solo tipo e identificador. El cliente consulta la API REST
para recuperar el dato actual. No se envían correos, nombres, tokens, precios
históricos ni líneas de pedidos por el canal.

| Aviso | Destinatarios | Recuperación |
|---|---|---|
| stock.changed + variante_id | Usuarios y administradores activos | GET /variantes/{id} y catálogo |
| pedido.changed + pedido_id | Propietario actual y administradores activos | GET /pedidos/{id} |
| ready, resync o heartbeat | La conexión autenticada | Consultar las vistas REST permitidas |

Cliente es la ficha vinculada a un usuario, no otro rol. La cuenta y el rol se
leen de PostgreSQL, sin confiar en el claim de rol del JWT. Se comprueba de nuevo
la cuenta durante la conexión y antes de enviar avisos privados. La expiración
del token termina la sesión. Los listados REST conservan sus propios filtros de
propietario; abrir WebSocket no amplía permisos.

## Decisión técnica

| Componente | Elegido | Alternativas consideradas |
|---|---|---|
| Transporte | WebSocket de FastAPI | Polling queda como recuperación periódica |
| Difusión | Redis Pub/Sub existente | Memoria no conecta trabajadores; NOTIFY añadiría otro mecanismo en PostgreSQL |
| Recuperación | REST al conectar, reconectar y periódicamente | Una cola durable/outbox no es necesaria para avisos de refresco; sería otro requisito de entrega |

Cada proceso tiene su propia suscripción Redis y sus propias conexiones.
El canal incluye WS_NAMESPACE y el UUID de identidad de la base/esquema de 006.
Los números /0 y /1 de Redis no aíslan Pub/Sub. Si se clonan bases conservando su
identidad, configurar namespaces de eventos distintos para separar entornos.

El cliente suscriptor asíncrono y el publicador síncrono usan pools separados,
con tiempos de espera y sin reintentos de publicación. La suscripción espera la
confirmación de Redis antes de anunciar que está disponible. Si se pierde la
conexión, vuelve a suscribirse y solicita resincronización a los clientes.

## Protocolo versión 1

1. Abrir la conexión desde un Origin incluido en WS_ALLOWED_ORIGINS. En producción
   usar HTTPS/WSS. No se aceptan comodines, ausencia de Origin ni parámetros de URL.
2. Enviar el primer mensaje en WS_AUTH_TIMEOUT segundos:

   ```json
   {"type":"authenticate","access_token":"<JWT privado>"}
   ```

   El token viaja en el mensaje, nunca en la URL. No publicarlo ni pegarlo en chats.
   El primer mensaje está limitado a 4096 bytes y no admite campos adicionales.
3. Esperar `ready`:

   ```json
   {"type":"ready","protocol":1,"resync_required":true,"notifications_available":true}
   ```

4. Recuperar por REST el catálogo y los pedidos permitidos del usuario.
5. Ante `stock.changed` o `pedido.changed`, volver a consultar el recurso indicado.
   Si se vuelve inaccesible o desaparece, respetar la respuesta REST 403/404.
6. El cliente puede enviar únicamente `{"type":"ping"}` y recibe `pong`. No se
   aceptan órdenes de escritura. Después de autenticar, los mensajes del cliente
   están limitados a 128 bytes.
7. El servidor envía `heartbeat` periódicamente con `resync_required=true`, incluso
   si llegan pings u otros avisos. Actualizar las vistas relevantes por REST.
   `notifications_available=false` indica que Redis no está disponible; REST
   continúa siendo la fuente de verdad.
8. `resync` después de reconectar Redis también exige refrescar por REST.

### Cierre y reconexión del cliente

- 1008: origen, autenticación, sesión o mensaje no permitido. No repetir sin
  corregir el problema; si expiró el token, volver a iniciar sesión.
- 1013: límite de suscripciones o cliente demasiado lento. Recuperar por REST y
  reintentar con espera progresiva (por ejemplo 1, 2, 4, 8 segundos, máximo 30).
- 1011 o pérdida de red: recuperar cuando la API esté disponible y reconectar
  con espera progresiva; después de cada conexión volver a consultar REST.

La reconexión del consumidor web está implementada en frontend/js/realtime.js (#54).
Sus pruebas de controlador y navegador se documentan en docs/interfaz.md; las pruebas
del servidor descritas aquí conservan su propio alcance.

## Activación local

1. Instalar requirements.txt en el entorno Python 3.12. Incluye websockets 17.4
   para el transporte de Uvicorn, además de Redis y la autenticación existentes.
2. Preparar las variables privadas de PostgreSQL y JWT_SECRET_KEY. Aplicar los
   scripts de usuarios 004/005 y la revisión de catálogo 006 si aún faltan.
   No volver a ejecutar 001 sobre tablas existentes. Esta entrega no añade SQL nuevo.
3. Preparar Redis local. Para una prueba temporal exclusiva:

   ```bash
   docker run --rm --name equipo3-eventos-pruebas -d -p 127.0.0.1:6390:6379 redis:8.10-alpine
   ```

4. Añadir los valores de docs/events.env.example al entorno privado. Usar
   CACHE_REDIS_URL=redis://127.0.0.1:6390/0 para el contenedor anterior. Activar
   WS_ENABLED=true y reiniciar FastAPI. No es necesario activar la caché HTTP:
   CACHE_ENABLED y WS_ENABLED son independientes, aunque comparten la URL Redis.
5. Arranque explícito del transporte probado:

   ```bash
   python -m uvicorn app.main:app --reload --ws websockets-sansio
   ```

6. Parar el contenedor propio al acabar: `docker stop equipo3-eventos-pruebas`.

Con WS_ENABLED=false no se crean publicador, suscriptor ni conexión Redis de
eventos, y el endpoint se rechaza con 1008. Si se activa sin la revisión 006,
el arranque falla: la aplicación no modifica el esquema automáticamente.

| Variable | Por defecto | Significado |
|---|---|---|
| WS_ENABLED | false | Activar el canal |
| WS_ALLOWED_ORIGINS | localhost:8000 y 127.0.0.1:8000 con http | Lista JSON de orígenes exactos |
| WS_NAMESPACE | equipo3:events:v1 | Separar aplicaciones/entornos |
| WS_AUTH_TIMEOUT | 5 | Tiempo para recibir autenticación, hasta 30 s |
| WS_HEARTBEAT_SECONDS | 15 | Intervalo de comprobación/resincronización, hasta 60 s |
| WS_MAX_CONNECTIONS | 100 | Suscripciones autenticadas máximas por proceso |
| WS_QUEUE_SIZE | 64 | Avisos pendientes máximos por conexión |

Las esperas Redis y el tamaño de pool usan la configuración de cache.md. Los
registros no incluyen tokens, URL Redis, mensajes recibidos ni datos privados.

## Transacciones y límites

Los servicios llaman a publish_committed solo después de db.commit correcto.
El publicador pertenece a la sesión de la petición, no a una variable global.
Si Redis falla, el cambio confirmado se conserva y la API mantiene su respuesta.
Un rollback no publica el aviso. La compra sigue verificando stock en PostgreSQL.

Pub/Sub no conserva mensajes perdidos: no hay garantía de entrega exacta ni
historial de avisos. Si el proceso cae entre commit y PUBLISH puede faltar un
aviso; por eso ready, reconexión y heartbeat requieren recuperar por REST. Los
avisos pueden llegar después de cambios más recientes: el ID conduce al estado
actual. No aplicar un stock almacenado en el mensaje como si fuera definitivo.

Las operaciones SQL directas y los servicios llamados fuera de una petición
sin publicador asociado no emiten estos avisos; se recuperan mediante REST.
Los cambios SQL de catálogo sí conservan la revisión de caché de #50.
Una cola durable/outbox sería necesaria si se exigiera conservar cada evento.

## Verificación

Sin fixtures que recrean bases:

```bash
python -m pytest --noconftest -p no:cacheprovider -q app/tests/test_websockets.py
```

Para integración, activar RUN_HTTP_POSTGRES=1, RUN_REDIS_TESTS=1 y una
CACHE_TEST_REDIS_URL explícita de Redis local exclusivo, junto a las variables
privadas de PostgreSQL/JWT. Después:

```bash
python -m unittest app.tests.test_websockets_postgres -v
```

Las pruebas crean y eliminan solo su esquema aleatorio de zapateria_test y
sus recursos Redis. La prueba de reconexión desconecta únicamente el suscriptor
identificado de su propio distribuidor. No ejecutar junto a la suite que borra
zapateria_test. No se modifica zapateria_dev ni se habilita el canal en ella.

Resultados observados: 36 pruebas específicas; selección conjunta de 261 pruebas
y 11 subpruebas; 16 ejecuciones de integración PostgreSQL/Redis (incluyen checks
base heredados). Se verificó difusión a dos clientes, privacidad de pedidos,
rol actual, cuenta revocada, rollback, fallo de publicación, cancelación repetida,
reconexión Redis y comunicación entre dos distribuidores independientes.

También se arrancó un Uvicorn temporal real en loopback con websockets-sansio,
autenticó una conexión JWT y recibió un cambio tras una petición HTTP real.
El servidor y el Redis temporal se cerraron. Python 3.12.10, Redis 8.10.3,
redis-py 8.2.0 y websockets 17.4. No se realizó prueba de carga, navegador real
ni despliegue distribuido en varios equipos.

WebSocket no es una operación HTTP de OpenAPI: no aparece como botón Try it out
en Swagger. El protocolo se documenta aquí; Swagger conserva las operaciones REST
de autenticación y recuperación de estado.

Referencia: [Redis Pub/Sub, entrega y aislamiento de canales](https://redis.io/docs/latest/develop/pubsub/).
