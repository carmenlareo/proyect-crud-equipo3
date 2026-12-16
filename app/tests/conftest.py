import os
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config.config import get_db as get_db_prod
from app.config.settings import settings
from app.main import app as fastapi_app
from app.api.dependencies import get_session

# --- Configuración de DB de pruebas ---
TEST_DB_NAME = "zapateria_test"


def _build_test_database_url() -> str:
    host = getattr(settings, "DB_HOST", None)
    port = getattr(settings, "DB_PORT", None)
    user = getattr(settings, "DB_USER", None)
    password = getattr(settings, "DB_PASSWORD", None)

    url_prefix = "postgresql+psycopg://"
    return f"{url_prefix}{user}:{password}@{host}:{port}/{TEST_DB_NAME}"


TEST_DATABASE_URL = _build_test_database_url()


def _create_engine_for_admin():
    """
    Engine apuntando a la DB de administración (postgres)
    para poder crear/drop la test DB.
    """
    host = getattr(settings, "DB_HOST", None)
    port = getattr(settings, "DB_PORT", None)
    user = getattr(settings, "DB_USER", None)
    password = getattr(settings, "DB_PASSWORD", None)

    url_prefix = "postgresql+psycopg://"
    admin_url = f"{url_prefix}{user}:{password}@{host}:{port}/postgres"
    return create_engine(admin_url, pool_pre_ping=True)


def _ensure_test_db_exists() -> None:
    if TEST_DB_NAME != "zapateria_test":
        raise RuntimeError(
            f"Creación cancelada: base de datos incorrecta ({TEST_DB_NAME})"
        )

    admin_engine = _create_engine_for_admin()

    with admin_engine.connect() as conn:
        conn = conn.execution_options(isolation_level="AUTOCOMMIT")

        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :dbname"),
            {"dbname": TEST_DB_NAME},
        ).scalar()

        if not exists:
            conn.execute(text(f"CREATE DATABASE {TEST_DB_NAME}"))  # noqa: S608


def _drop_test_db_if_exists() -> None:
    if TEST_DB_NAME != "zapateria_test":
        raise RuntimeError(
            f"Eliminación cancelada: base de datos incorrecta ({TEST_DB_NAME})"
        )

    admin_engine = _create_engine_for_admin()

    with admin_engine.connect() as conn:
        # IMPORTANTE: DROP DATABASE NO puede ir dentro de una transacción.
        conn = conn.execution_options(isolation_level="AUTOCOMMIT")

        # Cortamos conexiones a la DB para poder borrarla.
        conn.execute(
            text(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = :dbname
                  AND pid <> pg_backend_pid();
                """
            ),
            {"dbname": TEST_DB_NAME},
        )

        # Ahora sí: DROP DATABASE en AUTOCOMMIT
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB_NAME}"))  # noqa: S608


def _init_schema() -> None:
    db_dir = Path(__file__).resolve().parents[2] / "database"
    sql_files = [
        db_dir / "001_esquema.sql",
        db_dir / "004_usuarios.sql",
        db_dir / "005_sqlcliente_usuario.sql",
        db_dir / "006_cache_catalogo.sql",
    ]

    for sql_path in sql_files:
        assert sql_path.exists(), f"No existe el archivo SQL: {sql_path}"

    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)

    with test_engine.begin() as conn:
        for sql_path in sql_files:
            schema_sql = sql_path.read_text(encoding="utf-8")
            conn.exec_driver_sql(schema_sql, execution_options={"no_parameters": True})

def _reset_data_only() -> None:
    """
    Limpieza segura: borra contenidos manteniendo el esquema.
    """
    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)

    with test_engine.begin() as conn:
        current_db = conn.execute(text("SELECT current_database()")).scalar()

        if current_db != "zapateria_test":
            raise RuntimeError(
                f"Limpieza cancelada: base de datos incorrecta ({current_db})"
            )

        tables = conn.execute(
            text(
                """
                SELECT tablename
                FROM pg_catalog.pg_tables
                WHERE schemaname = 'public';
                """
            )
        ).fetchall()

        # Reset business rows only. The technical revision row must survive:
        # catalog TRUNCATE triggers update it inside this transaction.
        business_tables = {"clientes", "productos", "variantes", "pedidos", "detalles_pedido", "usuarios"}
        table_names = [t[0] for t in tables if t[0] in business_tables]
        assert "variantes" in table_names, (
            "Falta la tabla variantes en zapateria_test. "
            f"Tablas encontradas: {table_names}"
        )

        truncate_sql = (
            "TRUNCATE " + ", ".join(table_names) + " RESTART IDENTITY CASCADE"
        )
        conn.execute(text(truncate_sql))


def get_db_test() -> Generator[Session, None, None]:
    """
    Override del get_db usado por los routers.
    """
    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)

    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )

    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session", autouse=True)
def _setup_postgres_test_database() -> Generator[None, None, None]:
    if os.environ.get("RUN_FULL_POSTGRES_TESTS") != "1":
        raise RuntimeError(
            "Suite completa no activada. Usar python scripts/verify_advanced.py "
            "para ejecutar con PostgreSQL y Redis temporales exclusivos."
        )
    # 1) Recreate DB para partir limpio
    _drop_test_db_if_exists()
    _ensure_test_db_exists()

    # 2) Verificamos que conectamos a la base correcta
    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    with test_engine.connect() as conn:
        current_db = conn.execute(text("SELECT current_database()")).scalar()
        assert (
            current_db == TEST_DB_NAME
        ), f"Conectado a {current_db} en vez de {TEST_DB_NAME}"

    # 3) Cargar esquema base y migración de usuarios
    _init_schema()

    yield

    # 4) Limpieza final
    _drop_test_db_if_exists()


@pytest.fixture(autouse=True)
def _reset_tables_between_tests() -> Generator[None, None, None]:
    _reset_data_only()
    yield


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    # Guardar las dependencias originales.
    original_overrides = fastapi_app.dependency_overrides.copy()

    # Sustituir la conexión por la base de datos de pruebas.
    fastapi_app.dependency_overrides[get_db_prod] = get_db_test
    fastapi_app.dependency_overrides[get_session] = get_db_test

    try:
        with TestClient(fastapi_app) as c:
            yield c
    finally:
        # Restaurar las dependencias originales.
        fastapi_app.dependency_overrides.clear()
        fastapi_app.dependency_overrides.update(original_overrides)

@pytest.fixture
def admin_client(client: TestClient) -> Generator[TestClient, None, None]:
    """Authenticated client for business-rule tests; no real user is inserted."""
    from app.api.dependencies import get_current_user
    from app.modelos.usuario import Usuario

    saved = fastapi_app.dependency_overrides.copy()
    admin = Usuario(id=1, email="admin.test@example.com", nombre="Admin Test",
                    password_hash="unused", rol="admin", activo=True)
    fastapi_app.dependency_overrides[get_current_user] = lambda: admin
    try:
        yield client
    finally:
        fastapi_app.dependency_overrides.clear()
        fastapi_app.dependency_overrides.update(saved)
