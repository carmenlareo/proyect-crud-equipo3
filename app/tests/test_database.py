from __future__ import annotations

from decimal import Decimal


import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, DBAPIError


from app.config.settings import settings

TEST_DB_NAME = "zapateria_test"


def _db_url_for_tests() -> str:
    host = getattr(settings, "DB_HOST")
    port = getattr(settings, "DB_PORT")
    user = getattr(settings, "DB_USER")
    password = getattr(settings, "DB_PASSWORD")
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{TEST_DB_NAME}"


def _engine_connect():
    # Se importa aquí para que pytest pueda recoger el archivo sin inicializar nada raro
    from sqlalchemy import create_engine

    engine = create_engine(_db_url_for_tests(), pool_pre_ping=True)
    return engine.connect()


def test_db_is_zapateria_test():
    with _engine_connect() as conn:
        dbname = conn.execute(text("SELECT current_database()")).scalar()
    assert dbname == TEST_DB_NAME


def test_trigger_trg_sku_variante_exists():
    with _engine_connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT 1
                FROM pg_trigger
                WHERE tgname = 'trg_sku_variante'
                LIMIT 1
                """
            )
        ).fetchone()
    assert row is not None



def test_trigger_generates_sku_for_variante():
    """
    Comprueba que el trigger genera automáticamente
    el SKU de una variante.
    """
    with _engine_connect() as conn:

        # Insertar producto y recuperar su ID automático.
        product_id = conn.execute(
            text(
                """
                INSERT INTO productos
                    (nombre, marca, descripcion, precio, activo)
                VALUES
                    (:nombre, :marca, :descripcion, :precio, :activo)
                RETURNING id
                """
            ),
            {
                "nombre": "Zapatilla Sol",
                "marca": "MarcaTest",
                "descripcion": "Descripción para disparar trigger",
                "precio": Decimal("10.50"),
                "activo": True,
            },
        ).scalar_one()

        # Insertar variante sin proporcionar ID ni SKU.
        variante_id = conn.execute(
            text(
                """
                INSERT INTO variantes
                    (producto_id, talla, color, stock, activo)
                VALUES
                    (:producto_id, :talla, :color, :stock, :activo)
                RETURNING id
                """
            ),
            {
                "producto_id": product_id,
                "talla": "38",
                "color": "negro",
                "stock": 5,
                "activo": True,
            },
        ).scalar_one()

        conn.commit()

        # Recuperar el SKU generado por el trigger.
        sku = conn.execute(
            text(
                """
                SELECT sku
                FROM variantes
                WHERE id = :id
                """
            ),
            {"id": variante_id},
        ).scalar_one()

    # Verificar que el SKU generado es correcto.
    assert sku == "SOL-38-NEG"



def test_database_is_clean_between_tests():
    """
    Comprueba que las fixtures limpian los datos
    antes de comenzar una nueva prueba.
    """
    with _engine_connect() as conn:
        productos = conn.execute(
            text("SELECT COUNT(*) FROM productos")
        ).scalar_one()

        variantes = conn.execute(
            text("SELECT COUNT(*) FROM variantes")
        ).scalar_one()

    assert productos == 0
    assert variantes == 0



def test_product_rejects_negative_price():
    """
    Comprueba que PostgreSQL rechaza un producto
    con un precio negativo.
    """
    with _engine_connect() as conn:
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    """
                    INSERT INTO productos
                        (nombre, marca, descripcion, precio, activo)
                    VALUES
                        (:nombre, :marca, :descripcion, :precio, :activo)
                    """
                ),
                {
                    "nombre": "Zapatilla Sol",
                    "marca": "MarcaTest",
                    "descripcion": "Prueba de precio negativo",
                    "precio": Decimal("-10.50"),
                    "activo": True,
                },
            )

        conn.rollback()



def test_variante_rejects_negative_stock():
    """
    Comprueba que PostgreSQL rechaza una variante
    con stock negativo.
    """
    with _engine_connect() as conn:
        product_id = conn.execute(
            text(
                """
                INSERT INTO productos
                    (nombre, marca, descripcion, precio, activo)
                VALUES
                    (:nombre, :marca, :descripcion, :precio, :activo)
                RETURNING id
                """
            ),
            {
                "nombre": "Zapatilla Sol",
                "marca": "MarcaTest",
                "descripcion": "Prueba de stock negativo",
                "precio": Decimal("10.50"),
                "activo": True,
            },
        ).scalar_one()

        with pytest.raises(IntegrityError) as error:
            conn.execute(
                text(
                    """
                    INSERT INTO variantes
                        (producto_id, talla, color, stock, activo)
                    VALUES
                        (:producto_id, :talla, :color, :stock, :activo)
                    """
                ),
                {
                    "producto_id": product_id,
                    "talla": "38",
                    "color": "negro",
                    "stock": -5,
                    "activo": True,
                },
            )

        conn.rollback()

        assert error.value.orig.sqlstate == "23514"



def test_variante_rejects_invalid_size():
    """
    Comprueba que PostgreSQL rechaza una variante
    con una talla no permitida.
    """
    with _engine_connect() as conn:
        product_id = conn.execute(
            text(
                """
                INSERT INTO productos
                    (nombre, marca, descripcion, precio, activo)
                VALUES
                    (:nombre, :marca, :descripcion, :precio, :activo)
                RETURNING id
                """
            ),
            {
                "nombre": "Zapatilla Sol",
                "marca": "MarcaTest",
                "descripcion": "Prueba de talla incorrecta",
                "precio": Decimal("10.50"),
                "activo": True,
            },
        ).scalar_one()

        with pytest.raises(IntegrityError) as error:
            conn.execute(
                text(
                    """
                    INSERT INTO variantes
                        (producto_id, talla, color, stock, activo)
                    VALUES
                        (:producto_id, :talla, :color, :stock, :activo)
                    """
                ),
                {
                    "producto_id": product_id,
                    "talla": "45",
                    "color": "negro",
                    "stock": 5,
                    "activo": True,
                },
            )

        conn.rollback()

        assert error.value.orig.sqlstate == "23514"



def test_trigger_rejects_unknown_model():
    """
    Comprueba que el trigger rechaza una variante
    de un modelo sin código SKU acordado.
    """
    with _engine_connect() as conn:
        product_id = conn.execute(
            text(
                """
                INSERT INTO productos
                    (nombre, marca, descripcion, precio, activo)
                VALUES
                    (:nombre, :marca, :descripcion, :precio, :activo)
                RETURNING id
                """
            ),
            {
                "nombre": "Zapatilla Desconocida",
                "marca": "MarcaTest",
                "descripcion": "Prueba de modelo sin código SKU",
                "precio": Decimal("10.50"),
                "activo": True,
            },
        ).scalar_one()

        with pytest.raises(DBAPIError) as error:
            conn.execute(
                text(
                    """
                    INSERT INTO variantes
                        (producto_id, talla, color, stock, activo)
                    VALUES
                        (:producto_id, :talla, :color, :stock, :activo)
                    """
                ),
                {
                    "producto_id": product_id,
                    "talla": "38",
                    "color": "negro",
                    "stock": 5,
                    "activo": True,
                },
            )

        conn.rollback()

        assert "Modelo sin codigo SKU acordado" in str(error.value.orig)



def test_drop_database_rejects_non_test_database(monkeypatch):
    """
    Comprueba que se cancela la eliminación
    de una base distinta de zapateria_test.
    """
    from app.tests import conftest

    def forbidden_connection():
        pytest.fail("No debe abrirse una conexión administrativa")

    monkeypatch.setattr(
        conftest,
        "_create_engine_for_admin",
        forbidden_connection,
    )

    monkeypatch.setattr(
        conftest,
        "TEST_DB_NAME",
        "zapateria_dev",
    )

    with pytest.raises(RuntimeError, match="Eliminación cancelada"):
        conftest._drop_test_db_if_exists()



def test_reset_rejects_non_test_database(monkeypatch):
    """
    Comprueba que se cancela la limpieza
    si la base de datos efectiva no es la de pruebas.
    """
    from app.tests import conftest
    from unittest.mock import MagicMock

    fake_engine = MagicMock()
    fake_conn = fake_engine.begin.return_value.__enter__.return_value

    fake_conn.execute.return_value.scalar.return_value = "zapateria_dev"

    monkeypatch.setattr(
        conftest,
        "create_engine",
        lambda *args, **kwargs: fake_engine,
    )

    with pytest.raises(RuntimeError, match="Limpieza cancelada"):
        conftest._reset_data_only()

    fake_conn.execute.assert_called_once()



def test_client_uses_test_database(client):
    """
    Comprueba que TestClient consulta los productos
    almacenados en la base de datos de pruebas.
    """
    from app.tests import conftest


    override = conftest.fastapi_app.dependency_overrides.get(
        conftest.get_db_prod
    )

    assert override is not None
    assert override.__name__ == "get_db_test"


    with _engine_connect() as conn:
        product_id = conn.execute(
            text(
                """
                INSERT INTO productos
                    (nombre, marca, descripcion, precio, activo)
                VALUES
                    (:nombre, :marca, :descripcion, :precio, :activo)
                RETURNING id
                """
            ),
            {
                "nombre": "Zapatilla Sol",
                "marca": "MarcaTest",
                "descripcion": "Prueba de conexión TestClient",
                "precio": Decimal("25.50"),
                "activo": True,
            },
        ).scalar_one()

        conn.commit()

    response = client.get("/productos/")

    assert response.status_code == 200

    productos = response.json()

    assert len(productos) == 1
    assert productos[0]["id"] == product_id
    assert productos[0]["nombre"] == "Zapatilla Sol"
    assert productos[0]["descripcion"] == "Prueba de conexión TestClient"



def test_client_restores_original_dependencies():
    """
    Comprueba que la dependencia de pruebas
    no permanece activa después de utilizar TestClient.
    """
    from app.tests import conftest

    override = conftest.fastapi_app.dependency_overrides.get(
        conftest.get_db_prod
    )

    assert override is None
