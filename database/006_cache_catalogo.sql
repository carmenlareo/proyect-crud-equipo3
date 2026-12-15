-- Incremental, una vez, después de 001. No modifica datos de negocio existentes.
-- Con CACHE_ENABLED=false no es necesario para arrancar la API.
BEGIN;

CREATE TABLE cache_catalogo_revision (
    id SMALLINT PRIMARY KEY CHECK (id=1),
    incarnation UUID NOT NULL DEFAULT gen_random_uuid(),
    revision BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0)
);
INSERT INTO cache_catalogo_revision(id) VALUES (1);

CREATE FUNCTION invalidar_cache_catalogo() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    changed BIGINT;
BEGIN
    -- El esquema procede de PostgreSQL, no de entradas HTTP.
    EXECUTE format('UPDATE %I.cache_catalogo_revision SET revision=revision+1 WHERE id=1', TG_TABLE_SCHEMA);
    GET DIAGNOSTICS changed = ROW_COUNT;
    IF changed <> 1 THEN
        RAISE EXCEPTION 'Falta la revision del catalogo; restaurar configuracion antes de escribir';
    END IF;
    RETURN NULL;
END;
$$;

-- Diferir el cambio de revisión hasta el final de la transacción evita tomar
-- el bloqueo global de revisión mientras quedan filas de negocio por bloquear.
-- Otros lectores solo observan la revisión nueva cuando se confirma el COMMIT.
CREATE CONSTRAINT TRIGGER cache_productos_commit
AFTER INSERT OR UPDATE OR DELETE ON productos
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION invalidar_cache_catalogo();

CREATE CONSTRAINT TRIGGER cache_variantes_commit
AFTER INSERT OR UPDATE OR DELETE ON variantes
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION invalidar_cache_catalogo();

CREATE TRIGGER cache_productos_truncate
AFTER TRUNCATE ON productos FOR EACH STATEMENT
EXECUTE FUNCTION invalidar_cache_catalogo();

CREATE TRIGGER cache_variantes_truncate
AFTER TRUNCATE ON variantes FOR EACH STATEMENT
EXECUTE FUNCTION invalidar_cache_catalogo();

COMMENT ON TABLE cache_catalogo_revision IS
    'Version e identidad de catálogo para invalidación transaccional de caché; no guarda datos personales.';
COMMIT;
