from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.config.settings import settings


def _server_base_url() -> str:
    return settings.DATABASE_URL.rsplit("/", 1)[0]


def _test_database_url() -> str:
    return f"{_server_base_url()}/zapateria_test"


def _run_admin_sql(sql_statement: str) -> None:
    admin_engine = create_engine(
        f"{_server_base_url()}/postgres",
        isolation_level="AUTOCOMMIT",
    )
    try:
        with admin_engine.connect() as conn:
            conn.exec_driver_sql(sql_statement)
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session")
def test_engine():
    _run_admin_sql(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = 'zapateria_test' AND pid <> pg_backend_pid()"
    )
    _run_admin_sql("DROP DATABASE IF EXISTS zapateria_test")
    _run_admin_sql("CREATE DATABASE zapateria_test")

    engine = create_engine(_test_database_url())
    sql_script = Path("database/004_usuarios.sql").read_text(encoding="utf-8")

    raw_conn = engine.raw_connection()
    try:
        cursor = raw_conn.cursor()
        cursor.execute(sql_script)
        raw_conn.commit()
    finally:
        raw_conn.close()

    try:
        yield engine
    finally:
        engine.dispose()
        _run_admin_sql(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = 'zapateria_test' AND pid <> pg_backend_pid()"
        )
        _run_admin_sql("DROP DATABASE IF EXISTS zapateria_test")


@pytest.fixture
def db_connection(test_engine):
    with test_engine.connect() as conn:
        with conn.begin():
            conn.execute(text("TRUNCATE TABLE usuarios RESTART IDENTITY"))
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