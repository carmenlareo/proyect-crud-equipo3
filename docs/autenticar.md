# Autenticación JWT — Equipo 3

## Preparación

Configurar en el `.env` privado las variables PostgreSQL de `.env.example` y:

| Variable | Uso |
|---|---|
| JWT_SECRET_KEY | Secreto aleatorio privado de firma; no compartir ni guardar en Git |
| JWT_ALGORITHM | HS256 en la configuración acordada |
| ACCESS_TOKEN_EXPIRE_MINUTES | 60 por defecto |

Para generar un secreto local se puede usar `secrets.token_hex(32)` desde Python;
guardar el resultado solo en el entorno privado. No usar la clave de un ejemplo
como contraseña o secreto real. La aplicación no arranca con el secreto vacío.

En una base nueva aplicar 001 una vez. Para las cuentas de acceso y la ficha
vinculada aplicar 004_usuarios.sql y 005_sqlcliente_usuario.sql una sola vez.
No volver a crear las cinco tablas de negocio sobre una base existente.
Cache/WebSocket requieren además 006_cache_catalogo.sql cuando se activen.

## Cuenta inicial de administrador

El helper existente `app/services/seed_admin.py` crea una cuenta inicial desde
ADMIN_EMAIL, ADMIN_PASSWORD y ADMIN_NOMBRE. Esas variables se guardan únicamente
en el entorno privado; no hay credenciales iniciales fijas ni un registro público
de administradores. Si la cuenta existe, se conserva; no se cambia su rol ni su
contraseña automáticamente.

Después de preparar la configuración y las tablas, se puede invocar desde Python:

```python
from dotenv import load_dotenv
load_dotenv()
from app.config.config import SessionLocal
from app.services.seed_admin import ensure_initial_admin

with SessionLocal() as db:
    account = ensure_initial_admin(db)
    if account is None:
        print("Configurar ADMIN_EMAIL y ADMIN_PASSWORD en el entorno privado")
    elif account.rol != "admin":
        print("La cuenta existente se conserva; revisar su rol con el equipo")
    else:
        print("Cuenta inicial de administración disponible")
```

Este procedimiento modifica la base elegida: ejecutarlo únicamente al preparar
una instalación autorizada. No se ejecutó sobre zapateria_dev durante #52; las
pruebas usan cuentas ficticias en la instancia temporal.

## Login y Swagger

`POST /auth/login` recibe un formulario OAuth2: `username` contiene el correo de
la cuenta y `password` su contraseña. No recibe un cuerpo JSON. Con credenciales
válidas devuelve `access_token` y `token_type="bearer"`.

En `/docs`, pulsar Authorize e introducir ese correo en username y la contraseña.
Después ejecutar `GET /auth/me` para comprobar la cuenta autenticada. En clientes
HTTP, enviar `Authorization: Bearer <token privado>`. No publicar tokens ni incluirlos
en URLs, capturas, commits o informes.

| Situación | Respuesta |
|---|---|
| Login válido y cuenta activa | 200 con token |
| Correo/contraseña incorrectos o cuenta inactiva | 401, respuesta homogénea |
| Token ausente, inválido, expirado o cuenta inexistente/inactiva | 401 |
| Rol insuficiente o pedido ajeno | 403 |
| Token válido en /auth/me | Datos de la propia cuenta, sin hash de contraseña |

Los roles son admin y usuario; cliente es la ficha de negocio vinculada. El rol
actual se consulta en PostgreSQL. Un claim admin antiguo no concede permisos si
la cuenta fue degradada. Matriz completa: [permisos.md](permisos.md).

## Pruebas

Usar la [verificación avanzada](verificacion-avanzado.md) para ejecutar toda la
suite con PostgreSQL/Redis temporales, sin cambiar .env ni zapateria_dev:

```bash
python scripts/verify_advanced.py
```

La evidencia incluye login y /auth/me, contraseña incorrecta, cuenta inactiva,
caducidad, rol actual, propiedad de pedidos y el helper real de alta inicial
idempotente. El comando prepara su propia configuración de prueba. La suite
completa requiere activación explícita y no debe apuntar a una base compartida.

La interfaz web y el procedimiento de creación de otras cuentas se gestionan
en sus entregas correspondientes. No se ha añadido renovación automática de JWT.
