# Actualizaciones en tiempo real — preparación de #51

Estado: diseño local; el canal todavía no está implementado ni publicado.
Dependencias: permisos #49 integrados; caché #50 preparada en PR #85, sin fusionar.
Esta preparación no cambia el tablero ni da por completada la tarjeta.

## Objetivo y alcance

Avisar a usuarios autenticados de cambios confirmados de stock y de sus pedidos.
La API REST continúa siendo la fuente de verdad: los avisos indican qué volver a
consultar, no sustituyen las comprobaciones de existencias, propiedad o precio.
No se construye todavía la interfaz de la tarjeta #53.

## Decisión inicial

| Componente | Propuesta | Alternativa |
|---|---|---|
| Canal navegador/API | WebSocket de FastAPI | Polling como recuperación, no como canal principal |
| Difusión entre procesos | Redis Pub/Sub existente | Memoria no comunica trabajadores; NOTIFY requeriría otro mecanismo PostgreSQL |
| Recuperación | Volver a consultar REST al conectar, reconectar y ante pérdida | Cola duradera fuera del alcance de estos avisos de refresco |

Pub/Sub puede perder mensajes durante una desconexión y los números de base Redis
no aíslan sus canales. Usar un canal con namespace de entorno y la identidad de
la base/esquema de 006; no confiar solo en /0 frente a /1.
Referencia: https://redis.io/docs/latest/develop/pubsub/.

## Contrato propuesto

- Ruta: `/ws/events`, protocolo de mensajes JSON versión 1.
- Validar Origin contra una lista local/configurada antes de permitir conexión.
- Después de aceptar, exigir un primer mensaje de autenticación con JWT y un
  tiempo límite. No enviar el token en la URL ni registrarlo/eco en errores.
- Validar firma, expiración y cuenta activa con su rol actual de PostgreSQL.
- Roles: admin y usuario; cliente es la ficha vinculada, no otro rol.
- Tras autenticar: `ready` con `resync_required=true`; recuperar el estado por REST.
- Aviso de stock: tipo e ID de variante; sin datos de clientes o cuentas.
- Aviso de pedido: tipo e ID, solo al propietario actual o a un administrador.
- Volver a comprobar cuenta, caducidad y permisos durante la conexión. Un token
  antiguo con claim admin no convierte una cuenta usuario en administradora.
- Emitir tras commit, nunca antes ni después de rollback. Los servicios no deben
  deshacer pedidos confirmados porque falle la publicación del aviso.
- Repetir una cancelación ya aplicada no debe inventar otro cambio de stock.
- Las colas de cada conexión serán limitadas; cerrar conexiones lentas y pedir
  resincronización al volver, evitando crecimiento indefinido de memoria.
- Reconexión con espera progresiva y recuperación por REST. Avisos periódicos
  de resincronización cubrirán pérdidas de publicación sin desconexión visible.
- Cerrar suscripciones, conexiones y recursos al desconectar o detener la API.

## Archivos de implementación previstos

- `app/config/events.py`: activación, orígenes, límites y configuración privada.
- `app/services/events.py`: publicación y difusión compartida entre procesos.
- `app/api/ws.py`: protocolo y control de cada conexión.
- `app/api/routes.py`, `app/main.py`: registro e inicio/cierre.
- Servicios de variantes y pedidos: emitir después de confirmar los cambios.
- `app/tests/test_websockets.py`: contrato, autenticación, permisos y limpieza.
- Pruebas optativas PostgreSQL/Redis: commit, rollback y difusión entre clientes.

No introducir otras tarjetas, roles ni una segunda implementación de autenticación.

## Comprobaciones antes de entrega

1. Rechazar origen no permitido, JWT ausente/incorrecto/expirado y cuenta inactiva.
2. Conectar dos clientes y difundir a ambos cambios de stock confirmados.
3. Enviar pedidos solo a su propietario y a administradores; comprobar revocación.
4. No emitir cambios revertidos; publicar después de commit y tolerar fallo Redis.
5. Probar más de una instancia del distribuidor usando el mismo Redis temporal.
6. Desconectar, reconectar y recuperar el estado mediante REST.
7. Limpiar conexiones lentas, recursos y suscripciones; comprobar límites.
8. Conservar pruebas de permisos, pedidos y caché. Usar esquemas y namespaces
   exclusivos de tests, sin limpiar zapateria_dev ni bases compartidas.

La implementación y sus límites deben quedar documentados cuando existan;
este contrato no constituye evidencia de que las comprobaciones ya hayan pasado.
