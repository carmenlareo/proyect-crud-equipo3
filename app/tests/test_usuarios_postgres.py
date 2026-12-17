"""User constraints share the full test schema; never recreate a second database."""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.tests.conftest import TEST_DATABASE_URL


@pytest.fixture(scope="session")
def test_engine(_setup_postgres_test_database):
    # Depend explicitly on the one shared database lifecycle from conftest.
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, hide_parameters=True)
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT current_database()")) == "zapateria_test"
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_connection(test_engine):
    with test_engine.connect() as conn:
        # The common autouse fixture resets business rows. Preserve schema,
        # catalog revision and foreign-key relationships between test modules.
        yield conn


def test_insertar_usuario_valido_y_valores_por_defecto(db_connection):
    with db_connection.begin():
        row = db_connection.execute(
            text(
                "INSERT INTO usuarios (email, nombre, password_hash) "
                "VALUES ('ana.test@ejemplo.com', 'Ana Lopez', 'hash_seguro_123') "
                "RETURNING id, email, nombre, rol, activo"
            )
        ).fetchone()

    assert row is not None
    assert row.email == "ana.test@ejemplo.com"
    assert row.nombre == "Ana Lopez"
    assert row.rol == "usuario"
    assert row.activo is True


def test_rechaza_email_en_mayusculas_o_duplicado(db_connection):
    with db_connection.begin():
        db_connection.execute(
            text(
                "INSERT INTO usuarios (email, nombre, password_hash) "
                "VALUES ('ana.test@ejemplo.com', 'Ana Lopez', 'hash_seguro_123')"
            )
        )

    with pytest.raises(IntegrityError):
        with db_connection.begin():
            db_connection.execute(
                text(
                    "INSERT INTO usuarios (email, nombre, password_hash) "
                    "VALUES ('ANA.TEST@ejemplo.com', 'Ana Dos', 'hash_seguro_123')"
                )
            )

    with pytest.raises(IntegrityError):
        with db_connection.begin():
            db_connection.execute(
                text(
                    "INSERT INTO usuarios (email, nombre, password_hash) "
                    "VALUES ('ana.test@ejemplo.com', 'Ana Tres', 'hash_seguro_123')"
                )
            )


def test_rechaza_rol_invalido_y_nombre_vacio(db_connection):
    with pytest.raises(IntegrityError):
        with db_connection.begin():
            db_connection.execute(
                text(
                    "INSERT INTO usuarios (email, nombre, password_hash, rol) "
                    "VALUES ('rolmal@ejemplo.com', 'Usuario Rol', 'hash_seguro_123', 'superadmin')"
                )
            )

    with pytest.raises(IntegrityError):
        with db_connection.begin():
            db_connection.execute(
                text(
                    "INSERT INTO usuarios (email, nombre, password_hash) "
                    "VALUES ('nombremal@ejemplo.com', '   ', 'hash_seguro_123')"
                )
            )