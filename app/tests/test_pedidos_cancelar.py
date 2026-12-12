"""Validación y protección de devolución sin PostgreSQL."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario
from app.schemas.pedido import PedidoUpdateEstado
from app.schemas.variante import MAX_STOCK
from app.services.pedido_service import cambiar_estado_pedido
from app.utils.exceptions import ConflictoError


def _build_current_user(*, rol: str = "admin") -> Usuario:
    return Usuario(
        id=1,
        email="user.test@example.com",
        nombre="Usuario Test",
        password_hash="hashed_password",
        rol=rol,
        activo=True,
    )


@pytest.mark.parametrize('data', [{}, {'estado': None}, {'estado': 'anulado'},
    {'estado': True}, {'estado': 'CANCELADO'}, {'estado': 'cancelado', 'cantidad': 20}])
def test_invalid_cancellation_is_rejected_before_accessing_database(data):
    saved = app.dependency_overrides.copy()
    session = Mock()
    current_user = _build_current_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: current_user
    try:
        with TestClient(app) as client:
            response = client.patch('/pedidos/1/estado', json=data)
        assert response.status_code == 422
        session.scalar.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


@pytest.mark.parametrize('variant', [None, SimpleNamespace(stock=MAX_STOCK)])
def test_missing_variant_or_overflow_rolls_back(variant):
    session = Mock()
    order = SimpleNamespace(id=1, cliente_id=1, estado='pendiente',
        fecha_creacion=datetime.now(timezone.utc),
        detalles=[SimpleNamespace(variante_id=1, cantidad=2)])
    session.scalar.side_effect = [order, variant]
    with pytest.raises(ConflictoError):
        cambiar_estado_pedido(session, 1, PedidoUpdateEstado(estado='cancelado'))
    assert order.estado == 'pendiente'
    session.rollback.assert_called_once()
    session.commit.assert_not_called()