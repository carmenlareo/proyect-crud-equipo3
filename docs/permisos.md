# Roles y permisos — Equipo 3

## Estructura existente

Dos roles almacenados: `admin` y `usuario`. Cliente es la ficha de negocio
vinculada a una cuenta, no un tercer rol. No hay acceso de empleado. Esta
matriz conserva los roles de la implementación de Carmen y la estructura
confirmada por Iván: admin y usuario; cliente es la ficha vinculada.

| Operación | Sin sesión | Usuario activo | Administrador activo |
|---|---|---|---|
| Health, Swagger, catálogo (productos y variantes) | Sí | Sí | Sí |
| Login | Sí, con credenciales válidas | Sí | Sí |
| /auth/me | No: 401 | Su cuenta | Su cuenta |
| Crear ficha de cliente | No: 401 | Solo ficha nueva, con su correo; vínculo en servidor | Ficha nueva sin asignación automática |
| /clientes/me | No: 401 | Su ficha; 404 si no existe | Su ficha; 404 si no existe |
| Listar, consultar por ID, actualizar o desactivar clientes | No: 401 | No: 403 | Sí |
| Crear o modificar productos, variantes y stock | No: 401 | No: 403 | Sí |
| Crear pedido | No: 401 | Ficha previamente vinculada | Cualquier ficha activa |
| Listar, consultar y exportar pedidos | No: 401 | Solo propios | Todos según filtros |
| Completar/cancelar pedido pendiente | No: 401 | Solo propios | Cualquiera |

El catálogo público conserva el contrato existente: incluye inactivos salvo
filtro. No contiene datos personales. Ningún endpoint permite editar roles o
enviar `usuario_id` para reclamar una ficha. Los campos adicionales en clientes
se rechazan con 422; la asociación nueva se determina con el usuario autenticado.
Una ficha antigua con correo duplicado da conflicto, nunca se reasigna por correo.
La restricción única de usuario evita crear varias fichas para la misma cuenta.

## Autenticación y propiedad

Token ausente, inválido, expirado, cuenta inexistente o inactiva: 401.
Rol no permitido o pedido ajeno: 403. Se consulta el rol actual en PostgreSQL;
el claim `rol` de un JWT no concede privilegios si la cuenta fue degradada.
El propietario se verifica en el servidor, no en la interfaz. Conteo, listado
y CSV comparten el filtro de propietario. No se cachean cuentas, clientes ni
pedidos. El canal opcional /ws/events conserva roles y propiedad de pedidos; ver websockets.md (#51).

## Fichas antiguas sin propietario

No se vinculan al crear pedidos ni por coincidencia del correo. Su asociación
requiere una revisión administrativa de identidad. Esta entrega no añade un
endpoint para gestionar vínculos existentes ni altas/cambios de rol.

## Comprobación

`python -m pytest --noconftest -p no:cacheprovider -q app/tests/test_permissions.py app/tests/test_pedido_propiedad.py app/tests/test_pedidos_exportar_permisos.py`

Con PostgreSQL local aislado y `RUN_HTTP_POSTGRES=1`:
`python -m unittest app.tests.test_permissions_postgres app.tests.test_pedidos_exportar_postgres -v`

Preparar variables privadas en el entorno. Las pruebas optativas crean su propio
esquema de zapateria_test y solo limpian ese esquema; no ejecutar junto con las
fixtures generales que borran la base. No se modifica zapateria_dev.

Resultados: 77 pruebas unitarias seleccionadas y 11 subpruebas; 25 ejecuciones
PostgreSQL de permisos y propiedad superadas, incluidas comprobaciones base heredadas.
