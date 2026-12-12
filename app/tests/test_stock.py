"""Validación HTTP y rollback de stock, sin conexiones a PostgreSQL."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.variante import Variante
from app.schemas.variante import MAX_STOCK, VarianteCreate
from app.services.variante_service import cambiar_stock


def _override_stock_auth() -> None:
    """Sobrescribe las dependencias de autenticación y rol admin en las rutas de stock."""
    fake_admin = SimpleNamespace(id=1, email="admin@test.com", rol="admin", activo=True)
    app.dependency_overrides[get_current_user] = lambda: fake_admin

    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/variantes/{variante_id}/stock/"):
            for dep in route.dependant.dependencies:
                if dep.call is not None:
                    app.dependency_overrides[dep.call] = lambda: fake_admin


@pytest.mark.parametrize("operation", ["reposiciones", "ajustes"])
@pytest.mark.parametrize("data", [
    {}, {"cantidad": 0}, {"cantidad": True}, {"cantidad": "2"},
    {"cantidad": 2.0}, {"cantidad": 1.5}, {"cantidad": None},
    {"cantidad": MAX_STOCK + 1}, {"cantidad": -MAX_STOCK - 1},
    {"cantidad": 1, "stock": 20},
])
def test_invalid_movement_is_422_without_database_access(operation, data):
    saved = app.dependency_overrides.copy()
    session = Mock()
    app.dependency_overrides[get_db] = lambda: session
    _override_stock_auth()
    try:
        with TestClient(app) as client:
            response = client.post(f"/variantes/1/stock/{operation}", json=data)
        assert response.status_code == 422
        session.scalar.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_negative_replenishment_is_422():
    from pydantic import ValidationError
    from app.schemas.variante import ReposicionStock

    with pytest.raises(ValidationError):
        ReposicionStock(cantidad=-1)


def test_creation_rejects_stock_outside_postgresql_integer():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        VarianteCreate(producto_id=1, talla="38", color="negro", stock=MAX_STOCK + 1)


@pytest.mark.parametrize("stage", ["scalar", "flush", "commit"])
def test_database_failure_rolls_back_without_returning_success(stage):
    session = Mock()
    session.scalar.return_value = Variante(
        id=1, producto_id=1, sku="SOL-38-NEG", talla="38", color="negro", stock=5, activo=True)
    error = SQLAlchemyError("fallo ficticio")
    getattr(session, stage).side_effect = error
    with pytest.raises(SQLAlchemyError) as caught:
        cambiar_stock(session, 1, 3)
    assert caught.value is error
    session.rollback.assert_called_once()
    if stage != "commit":
        session.commit.assert_not_called()


def test_swagger_separates_state_and_stock_operations():
    schema = app.openapi()
    fields = schema['components']['schemas']['VarianteUpdate']['properties']
    assert set(fields) == {'activo'}
    for operation in ('reposiciones', 'ajustes'):
        responses = schema['paths'][f'/variantes/{{variante_id}}/stock/{operation}']['post']['responses']
        assert {'200', '404', '409', '422'}.issubset(responses)