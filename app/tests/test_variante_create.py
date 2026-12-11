"""Validación de entrada de variantes; no utiliza PostgreSQL."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario
from app.schemas.variante import VarianteCreate


def _admin_user() -> Usuario:
    return Usuario(
        id=1,
        email="admin@test.com",
        nombre="Admin Test",
        password_hash="hashed_password",
        rol="admin",
        activo=True,
    )


def _regular_user() -> Usuario:
    return Usuario(
        id=2,
        email="usuario@test.com",
        nombre="Usuario Test",
        password_hash="hashed_password",
        rol="usuario",
        activo=True,
    )


def payload(**changes):
    return dict(producto_id=1, talla="38", color="negro", **changes)


@pytest.mark.parametrize("stock", [0, 1, 25])
def test_stock_entero_no_negativo(stock):
    assert VarianteCreate(**payload(stock=stock)).stock == stock


def test_stock_omitido_es_cero():
    assert VarianteCreate(**payload()).stock == 0


@pytest.mark.parametrize("stock", [-1, 1.5, 2.0, True, False, "2", None])
def test_rechazar_stock_no_entero_o_negativo(stock):
    with pytest.raises(ValidationError):
        VarianteCreate(**payload(stock=stock))


@pytest.mark.parametrize("field,value", [("sku", "SKU-MANUAL"), ("id", 99), ("precio", 15)])
def test_rechazar_campos_que_no_pertenecen_al_registro(field, value):
    with pytest.raises(ValidationError) as caught:
        VarianteCreate(**payload(**{field: value}))
    assert caught.value.errors()[0]["type"] == "extra_forbidden"


@pytest.mark.parametrize("field,value", [("talla", "41"), ("color", "azul")])
def test_talla_y_color_fuera_del_catalogo(field, value):
    data = payload()
    data[field] = value
    with pytest.raises(ValidationError):
        VarianteCreate(**data)


@pytest.mark.parametrize("changes", [{"sku": "SKU-PRIVADO"}, {"stock": 1.5}, {"stock": True}, {"stock": -1}])
def test_api_responde_422_antes_de_insertar(changes):
    saved = app.dependency_overrides.copy()
    session = Mock()
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.post("/variantes/", json=payload(**changes))
        assert response.status_code == 422
        assert "SKU-PRIVADO" not in response.text
        session.get.assert_not_called()
        session.add.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_regular_user_cannot_create_variante():
    saved = app.dependency_overrides.copy()
    session = Mock()
    regular = _regular_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: regular
    try:
        with TestClient(app) as client:
            response = client.post("/variantes/", json=payload())
        assert response.status_code == 403
        session.get.assert_not_called()
        session.add.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_swagger_no_admite_sku_en_variante_create():
    schema = VarianteCreate.model_json_schema()
    assert schema["additionalProperties"] is False
    assert "sku" not in schema["properties"]