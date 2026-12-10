-- PostgreSQL. Script incremental para añadir cuentas de acceso (usuarios).
-- Conserva intactos clientes, catalogo (productos, variantes) y pedidos.
-- No inserta contraseñas fijas: el alta inicial debe hacerse de forma segura.
BEGIN;

CREATE TABLE IF NOT EXISTS usuarios (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email VARCHAR(254) NOT NULL UNIQUE
        CHECK (email = lower(btrim(email)) AND email <> ''),
    nombre VARCHAR(120) NOT NULL CHECK (btrim(nombre) <> ''),
    password_hash VARCHAR(255) NOT NULL CHECK (btrim(password_hash) <> ''),
    rol VARCHAR(20) NOT NULL DEFAULT 'usuario'
        CHECK (rol IN ('usuario', 'admin')),
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS ix_usuarios_rol_activo ON usuarios(rol, activo);

COMMIT;