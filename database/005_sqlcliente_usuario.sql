-- Vincular cada ficha de cliente (opcional) con una cuenta de usuario.
BEGIN;

ALTER TABLE clientes
ADD COLUMN usuario_id BIGINT UNIQUE REFERENCES usuarios(id) ON DELETE SET NULL;

CREATE INDEX ix_clientes_usuario_id ON clientes(usuario_id);

COMMENT ON COLUMN clientes.usuario_id IS
    'Cuenta de usuario propietaria de esta ficha de cliente (opcional, 1 a 0..1).';

COMMIT;