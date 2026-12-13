# Autenticación JWT y comprobación de pruebas (Issue #26)

Documentación técnica y evidencias de ejecución del sistema de autenticación basado en **JWT** (`PyJWT`) y hash de contraseñas con **`bcrypt`**, ejecutado contra la base de datos aislada `zapateria_test` sin alterar `zapateria_dev`.

---

## 1. Arquitectura y archivos implementados

Se ha seguido la convención de estructura existente en el proyecto:

- **`app/services/auth_service.py`**: generación y verificación de hashes con `bcrypt`, creación y decodificación de tokens JWT con algoritmo explícito (`HS256`), caducidad (`exp`) y secreto configurado por entorno (`JWT_SECRET_KEY`), además de validación de credenciales (`authenticate_user`).
- **`app/api/dependencies.py`**: esquema `OAuth2PasswordBearer(tokenUrl="/auth/login")` integrado con Swagger UI y dependencias `get_current_user` y `require_admin`.
- **`app/api/routers/auth.py`**:
  - `POST /auth/login`: recibe credenciales mediante `OAuth2PasswordRequestForm`, normaliza el correo (`strip().lower()`) y devuelve `access_token` (`bearer`).
  - `GET /auth/me`: devuelve el perfil del usuario autenticado (`UsuarioResponse`).
- **`app/tests/test_auth.py`**: suite de pruebas automatizadas sobre `zapateria_test`.

---

## 2. Reglas de seguridad y respuestas coherentes

| Escenario | Endpoint | Código HTTP | Respuesta / Comportamiento |
| :--- | :--- | :---: | :--- |
| Credenciales válidas (usuario activo) | `POST /auth/login` | `200 OK` | Devuelve `access_token` y `token_type: "bearer"`. |
| Contraseña incorrecta o email inexistente | `POST /auth/login` | `401 Unauthorized` | `"Email o contraseña incorrectos"` (no revela si la cuenta existe). |
| Usuario inactivo (`activo = False`) | `POST /auth/login` | `401 Unauthorized` | `"Email o contraseña incorrectos"` (respuesta homogénea). |
| Token válido en cabecera `Authorization` | `GET /auth/me` | `200 OK` | Devuelve `id`, `email`, `nombre`, `rol` y `activo`. |
| Token ausente, alterado o caducado | `GET /auth/me` | `401 Unauthorized` | `"Credenciales inválidas o token expirado"`. |

> **Nota sobre control de intentos en `/auth/login`:** Queda registrado como ampliación futura en el backlog según el alcance acordado para esta entrega.

---

## 3. Comandos ejecutados y resultados

### Ejecución de la suite de autenticación en `zapateria_test`

Se emplea una clave `JWT_SECRET_KEY` de al menos 32 bytes para cumplir con la recomendación de longitud HMAC-SHA256 (RFC 7518 Section 3.2) y evitar advertencias de `PyJWT`:


```bash

JWT_SECRET_KEY="clave-de-prueba-super-segura-32chars!" PYTHONPATH=. pytest app/tests/test_auth.py -v


```todos los test PASSED =================================== 102 passed, 28 skipped, 11 subtests passed in 30.18s ===================================

PYTHONPATH=. pytest app/tests -v

python -m pytest

para ejecutar 005_sqlcliente_usuario.sql

psql -U <usuario> -h <host> -d <nombre_bd> -f ruta/al/archivo/005_sqlcliente_usuario.sql
