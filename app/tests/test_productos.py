from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text

from app.tests.conftest import TEST_DATABASE_URL


def test_registrar_producto_valido(client):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "marca": "Marca de prueba",
            "descripcion": "Zapatilla cómoda de uso diario",
            "precio": "49.90",
        },
    )
    assert respuesta.status_code == 201

    producto = respuesta.json()

    assert isinstance(producto["id"], int)
    assert producto["nombre"] == "Zapatilla Sol"
    assert producto["marca"] == "Marca de prueba"
    assert producto["descripcion"] == "Zapatilla cómoda de uso diario"
    assert Decimal(str(producto["precio"])) == Decimal("49.90")
    assert producto["activo"] is True

def test_registrar_producto_sin_campos_opcionales(client):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "Zapato Terra",
            "precio": "69.90",
        },
    )

    assert respuesta.status_code == 201

    producto = respuesta.json()

    assert isinstance(producto["id"], int)
    assert producto["nombre"] == "Zapato Terra"
    assert producto["marca"] is None
    assert producto["descripcion"] is None
    assert Decimal(str(producto["precio"])) == Decimal("69.90")
    assert producto["activo"] is True


@pytest.mark.parametrize(
    "precio",
    ["0", "-10.50", "49.999", "49,90", "abc", None],
)
def test_registrar_producto_precio_invalido(client, precio):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "Bota Luna",
            "precio": precio,
        },
    )

    assert respuesta.status_code == 422

@pytest.mark.parametrize(
    "nombre",
    ["", "   ", None, "A" * 151],
)
def test_registrar_producto_nombre_invalido(client, nombre):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": nombre,
            "precio": "49.90",
        },
    )

    assert respuesta.status_code == 422

@pytest.mark.parametrize(
    "datos",
    [
        {"nombre": "Bota Luna"},
        {"precio": "89.90"},
        {},
    ],
)
def test_registrar_producto_sin_campos_obligatorios(client, datos):
    respuesta = client.post(
        "/productos/",
        json=datos,
    )

    assert respuesta.status_code == 422

@pytest.mark.parametrize(
    "nombre, precio",
    [
        ("Zapatilla Sol", "49.90"),
        ("Zapato Terra", "69.90"),
        ("Bota Luna", "89.90"),
    ],
)
def test_registrar_modelos_catalogo(client, nombre, precio):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": nombre,
            "precio": precio,
        },
    )

    assert respuesta.status_code == 201

    producto = respuesta.json()

    assert producto["nombre"] == nombre
    assert Decimal(str(producto["precio"])) == Decimal(precio)
    assert producto["activo"] is True

def test_registrar_producto_persistencia(client):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "Bota Luna",
            "marca": "Marca de prueba",
            "descripcion": "Bota de invierno",
            "precio": "89.90",
        },
    )

    assert respuesta.status_code == 201

    producto_id = respuesta.json()["id"]

    engine = create_engine(TEST_DATABASE_URL)

    try:
        with engine.connect() as conn:
            producto = conn.execute(
                text(
                    """
                    SELECT id, nombre, marca, descripcion, precio, activo
                    FROM productos
                    WHERE id = :id
                    """
                ),
                {"id": producto_id},
            ).mappings().one()

            assert producto["id"] == producto_id
            assert producto["nombre"] == "Bota Luna"
            assert producto["marca"] == "Marca de prueba"
            assert producto["descripcion"] == "Bota de invierno"
            assert producto["precio"] == Decimal("89.90")
            assert producto["activo"] is True
    finally:
        engine.dispose()

def test_registrar_producto_normaliza_nombre(client):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "  Zapatilla Sol  ",
            "precio": "49.90",
        },
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["nombre"] == "Zapatilla Sol"


def test_registrar_producto_marca_demasiado_larga(client):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "Zapato Terra",
            "marca": "A" * 81,
            "precio": "69.90",
        },
    )
    assert respuesta.status_code == 422


def test_registrar_producto_inactivo(client):
    respuesta = client.post(
        "/productos/",
        json={
            "nombre": "Bota Luna",
            "precio": "89.90",
            "activo": False,
        },
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["activo"] is False
