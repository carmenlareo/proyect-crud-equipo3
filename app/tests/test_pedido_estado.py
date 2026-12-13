"""Validación y rollback de cambios de estado sin PostgreSQL."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.config.config import get_db
from app.main import app
from app.schemas.pedido import PedidoUpdateEstado
from app.services.pedido_service import cambiar_estado_pedido


@pytest.mark.parametrize('data', [{}, {'estado': None}, {'estado': 'enviado'},
    {'estado': True}, {'estado': 1}, {'estado': 'COMPLETADO'},
    {'estado': 'completado', 'stock': 10}])
def test_invalid_state_does_not_access_database(data):
    saved = app.dependency_overrides.copy()
    session = Mock()
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as client:
            response = client.patch('/pedidos/1/estado', json=data)
        assert response.status_code == 422
        session.scalar.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


@pytest.mark.parametrize('stage', ['scalar', 'flush', 'commit'])
def test_database_failure_rolls_back(stage):
    session = Mock()
    session.scalar.return_value = SimpleNamespace(
        id=1, cliente_id=1, cliente=SimpleNamespace(id=1, nombre='Cliente ficticio'),
        estado='pendiente', detalles=[], fecha_creacion=datetime.now(timezone.utc))
    error = SQLAlchemyError('fallo ficticio')
    getattr(session, stage).side_effect = error
    with pytest.raises(SQLAlchemyError):
        cambiar_estado_pedido(session, 1, PedidoUpdateEstado(estado='completado'))
    session.rollback.assert_called_once()
    if stage != 'commit':
        session.commit.assert_not_called()
