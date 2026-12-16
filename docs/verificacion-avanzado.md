# Verificación conjunta del nivel avanzado — #52

## Alcance

Se verifica el candidato que incluye JWT, permisos, caché y avisos WebSocket.
La PR #90 de #51 ya está integrada en develop. Esta entrega incorpora además
la automatización de Valentina (#15, PR #91) y la adapta para ejecutar la suite
completa en un job con PostgreSQL y Redis exclusivos e informe JUnit.
La tarjeta #52 queda pendiente de la integración de su propia PR.

## Requisitos y evidencias

| Requisito | Implementación | Evidencia automatizada | Guía |
|---|---|---|---|
| Usuarios y esquema | usuarios, vínculo opcional de clientes, SQL 004/005 | test_usuarios_postgres.py, test_admin_seed.py | autenticar.md, database/ |
| Login y JWT | /auth/login y /auth/me | test_auth.py, test_permissions_postgres.py | autenticar.md |
| Caducidad y cuentas inactivas | JWT y consulta de cuenta actual | test_auth.py, test_permissions.py, test_websockets_postgres.py | permisos.md |
| Roles y propiedad | admin/usuario, ficha propia y filtros de pedidos | test_permissions*.py, test_pedido_propiedad.py, test_pedidos_exportar*.py | permisos.md |
| Acierto y TTL de caché | Redis, claves y revisión de catálogo | test_cache*.py, test_catalog_cache*.py | cache.md |
| Invalidación y recuperación | SQL 006 y claves versionadas | test_catalog_cache_postgres.py | cache.md |
| Avisos en tiempo real | /ws/events y Redis compartido | test_websockets.py, test_websockets_postgres.py | websockets.md |
| Funcionalidad previa | clientes, productos, variantes, pedidos y CSV | Suite completa app/tests, incluyendo concurrencia y restricciones | pedidos.md, variantes.md, pruebas.md |

Los nombres de archivo de la tabla corresponden a `app/tests/`; las guías están
en `docs/`. La ejecución incluye las pruebas optativas PostgreSQL y Redis,
no únicamente pruebas unitarias con dobles.

## Ejecutar sin tocar bases existentes

Requisitos: Python 3.12 con requirements.txt instalado y Docker Desktop con el
motor Linux arrancado. El ejecutor no instala paquetes, no modifica .env ni
configura zapateria_dev. Comprobar primero que se usa el entorno del proyecto:

```bash
python --version
python -m pip install -r requirements.txt
```

Obtener las imágenes oficiales fijadas si todavía no están disponibles:

```bash
docker pull postgres@sha256:f1ea2a1a4fb7b68d4836be1fdcb8a6466a89b072158bf9d97663600538c294c5
docker pull redis@sha256:7958cfbb9d152f87dadfbc89f1b0b15938f0b81ff8982feb327476f4911935c3
```

Desde la raíz del repositorio:

```bash
python scripts/verify_advanced.py
```

El ejecutor:

1. Comprueba la sintaxis de Python antes de arrancar servicios.
2. Crea PostgreSQL 18.6 y Redis temporales con nombres/etiquetas únicos,
   almacenamiento temporal y puertos aleatorios accesibles solo por loopback.
3. Genera credenciales de prueba nuevas y verifica la identidad del servidor.
4. Pasa por entorno una configuración controlada; no usa credenciales de la
   base de desarrollo. Activa RUN_HTTP_POSTGRES, RUN_REDIS_TESTS y RUN_FULL_POSTGRES_TESTS.
5. Ejecuta `python -m pytest -p no:cacheprovider -q --tb=short app/tests`, con
   JUnit XML y sin omitir módulos. Las fixtures solo alcanzan el PostgreSQL propio.
6. Guarda log, JUnit y resumen de versiones/resultados en
   `output/advanced-verification/`, excluido de Git. Redacta las credenciales de
   prueba en esos informes; revisar también antes de compartir cualquier log.
7. Elimina exclusivamente los contenedores de la ejecución al terminar,
   incluso si los tests fallan. No borra imágenes ni contenedores de otras tareas.

Una interrupción forzada del proceso o del ordenador puede impedir la limpieza;
usar el run_id/etiqueta del informe para identificar solo esos recursos antes
de cualquier limpieza manual. No utilizar podas globales de Docker.

Las fixtures generales recrean `zapateria_test`; por eso se usa la instancia
temporal exclusiva. No ejecutar directamente la suite completa contra una
instancia compartida de PostgreSQL. Las pruebas optativas individuales con
esquemas aislados siguen documentadas en las guías específicas.

## Correcciones necesarias para la ejecución conjunta

1. La limpieza global vaciaba también `cache_catalogo_revision`. Sus triggers
   encontraban una tabla sin fila y abortaban antes del primer caso. Ahora solo
   se limpian las seis tablas de negocio y se conserva la revisión técnica.
2. La fixture de usuarios recreaba `zapateria_test` con solo usuarios; las pruebas
   siguientes perdían las tablas del catálogo. Ahora depende del ciclo de vida
   común y reutiliza el esquema completo. La base se inicializa y elimina una vez.

La suite completa exige además RUN_FULL_POSTGRES_TESTS=1 antes de recrear la
base. El ejecutor activa esa opción dentro de su entorno controlado; una
invocación accidental de pytest sin la opción se detiene antes de tocar bases.
Las pruebas unitarias seleccionadas se pueden ejecutar con --noconftest.

Ambos problemas se reprodujeron en servicios temporales antes de corregirlos.
No se modificaron reglas de negocio ni datos de desarrollo. Estos cambios deben
coordinarse con #15 al integrar para conservar una sola infraestructura de tests.

## Ejemplos manuales de Swagger

Swagger muestra las operaciones HTTP en `/docs`. En un entorno preparado con
004/005/006 y una cuenta de prueba, el login acepta `username` con el correo y
`password`; usar Authorize para comprobar /auth/me y rutas protegidas. No publicar
tokens ni contraseñas en capturas o informes.

- Usuario normal: puede crear su propia ficha nueva, consultar /clientes/me y
  gestionar pedidos propios; crear productos debe responder 403.
- Administrador: puede gestionar catálogo, clientes y pedidos.
- Sin token o con cuenta inactiva/token expirado: rutas protegidas responden 401.
- La caché se activa mediante CACHE_ENABLED; su acierto se observa en las pruebas,
  no se presupone por ver dos respuestas iguales en Swagger.
- WebSocket no aparece como Try it out en OpenAPI; su protocolo y recuperación
  están en websockets.md. La prueba de integración incluye transporte Uvicorn real.

Estas instrucciones manuales no significan que se haya preparado la cuenta o la
base local del usuario. La evidencia de esta entrega procede del entorno temporal.

## Límites

La comprobación no incluye interfaz de navegador, carga, despliegue en nube ni
servicio externo de notificaciones. No implica certificación de ausencia de fallos.
Redis Pub/Sub puede perder avisos: los clientes recuperan estado por REST. La
caché reduce lecturas del catálogo pero añade consultas de revisión; cache.md
registra el recuento y no afirma una mejora de latencia no medida.

## Resultado de la ejecución

Ejecución final del 15 de diciembre de 2026: **525 pruebas y 138 subpruebas
superadas**, sin errores, fallos ni casos omitidos. pytest terminó en 76,72 s.
JUnit contabiliza 663 casos al sumar pruebas y subpruebas; no son 663 funciones
de prueba independientes.

- Python 3.12.10, PostgreSQL 18.6 y Redis 8.10.3.
- FastAPI 0.165.0, SQLAlchemy 2.0.58, Psycopg 3.3.9, pytest 9.2.0,
  redis-py 8.2.0 y websockets 17.4.
- exit_code=0, failures=0, errors=0, skipped=0; contenedores propios eliminados.
- El código Python/SQL conserva la huella registrada al iniciar la ejecución.
- La configuración .env y zapateria_dev no se modificaron.

Resumen sin credenciales: [evidencia JSON](evidencias/verificacion-avanzado-2026-12-15.json).
Las versiones instaladas de ese entorno se conservan en requirements-verified.txt;
no se sustituyeron las dependencias generales acordadas en requirements.txt.
Los informes completos se generan localmente y están excluidos de Git.

La evidencia valida este candidato en un entorno temporal. Para cerrar la
tarjeta, integrar la PR de #52, comprobar el árbol final
y conservar el informe. No equivale a una instalación local de cada integrante.

### Correcciones comprobadas en esta entrega

- La limpieza de datos conserva la revisión técnica de caché.
- Las pruebas de usuarios comparten el ciclo de vida del esquema completo;
  ya no eliminan las tablas que necesitan las pruebas siguientes.
- El cierre WebSocket protege la limpieza de tareas frente a cancelaciones;
  la prueba repite diez veces la conexión y desconexión de dos clientes.
- Las pruebas de administrador inicial invocan la función real de la aplicación.
- Tres pruebas verifican que la suite completa se detiene antes de acceder a
  bases si falta la opción explícita del ejecutor.

Las versiones registradas representan el entorno utilizado; no se ha repetido
la instalación de todas las dependencias en un entorno vacío.

## Verificación tras incorporar PR #91 (16/12/2026)

Resultado: **525 pruebas y 138 subpruebas superadas**, sin fallos,
errores ni casos omitidos. Duración pytest: 110.51 s. Los contenedores propios
se eliminaron y la huella Python/SQL coincide con el código probado.
Se mantienen las versiones del entorno local registradas en la evidencia.

[Resumen actualizado](evidencias/verificacion-avanzado-2026-12-16.json).
La evidencia anterior del 15/12 se conserva como historial. Actions comprueba
además la instalación desde requirements.txt en un entorno Ubuntu limpio.
