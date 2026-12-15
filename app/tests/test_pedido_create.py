"""Validación y agrupación de pedidos sin PostgreSQL."""
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario
from app.schemas.pedido import PedidoCreate


def _build_admin_user() -> Usuario:
    return Usuario(
        id=1,
        email="admin.test@example.com",
        nombre="Admin Test",
        password_hash="hashed_password",
        rol="admin",
        activo=True,
    )


@pytest.mark.parametrize('data', [
    {'cliente_id': 1, 'detalles': []},
    {'cliente_id': True, 'detalles': [{'variante_id': 1, 'cantidad': 1}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': 0}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': -1}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': True}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': '2'}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': 2.0}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': None}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': 1, 'precio_unitario': 0.01}]},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': 1}], 'total': 0.01},
    {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': 2147483648}]},
])
def test_invalid_order_never_accesses_database(data):
    saved = app.dependency_overrides.copy()
    session = Mock()
    admin_user = _build_admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin_user
    try:
        with TestClient(app) as client:
            response = client.post('/pedidos/', json=data)
        assert response.status_code == 422
        session.get.assert_not_called()
        session.scalar.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_repeated_variants_are_grouped_without_modifying_input():
    details = [{'variante_id': 5, 'cantidad': 2}, {'variante_id': 2, 'cantidad': 1},
               {'variante_id': 5, 'cantidad': 3}]
    order = PedidoCreate(cliente_id=1, detalles=details)
    assert [(d.variante_id, d.cantidad) for d in order.detalles] == [(2, 1), (5, 5)]
    assert len(details) == 3
    assert details[0]['cantidad'] == 2


def test_grouped_quantity_cannot_overflow_integer():
    with pytest.raises(ValidationError):
        PedidoCreate(cliente_id=1, detalles=[
            {'variante_id': 1, 'cantidad': 2147483647}, {'variante_id': 1, 'cantidad': 1}])


def test_subtotal_uses_decimal_and_two_decimal_places():
    from app.schemas.detalle_pedido import DetallePedidoOut, VariantePedidoOut

    variante = VariantePedidoOut(
        id=1,
        producto="Zapatilla Sol",
        sku="SOL-38-NEG",
        talla="38",
        color="negro",
    )
    line = DetallePedidoOut(
        id=1,
        pedido_id=1,
        variante_id=1,
        variante=variante,
        cantidad=3,
        precio_unitario=Decimal("19.99"),
    )

    assert line.subtotal == Decimal("59.97")
    assert line.model_dump(mode="json")["subtotal"] == "59.97"