"""Regresiones de permisos introducidas al integrar CSV con autenticación."""
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario
from app.services import pedido_service


@pytest.fixture
def isolated_client():
    saved = app.dependency_overrides.copy()
    session = Mock()
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, session
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def user(role="usuario"):
    return Usuario(id=17, nombre="Persona ficticia", email="test@example.com",
                   rol=role, activo=True, password_hash="not-used")


def test_csv_requires_authentication(isolated_client):
    client, session = isolated_client
    with patch.object(pedido_service, "listar_pedidos_para_exportar") as service:
        response = client.get("/pedidos/exportar")
    assert response.status_code == 401
    service.assert_not_called()
    session.execute.assert_not_called()


@pytest.mark.parametrize("role", ["admin", "usuario"])
def test_csv_forwards_authenticated_user_and_filters(isolated_client, role):
    client, session = isolated_client
    current = user(role)
    app.dependency_overrides[get_current_user] = lambda: current
    with patch.object(pedido_service, "listar_pedidos_para_exportar", return_value=[]) as service:
        response = client.get("/pedidos/exportar", params={"cliente_id": 9, "estado": "pendiente"})
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert service.call_args.args == (session,)
    assert service.call_args.kwargs["current_user"] is current
    assert service.call_args.kwargs["cliente_id"] == 9
    assert service.call_args.kwargs["estado"] == "pendiente"


def test_csv_rejects_unknown_role(isolated_client):
    client, _ = isolated_client
    app.dependency_overrides[get_current_user] = lambda: user("otro")
    with patch.object(pedido_service, "listar_pedidos_para_exportar") as service:
        assert client.get("/pedidos/exportar").status_code == 403
    service.assert_not_called()


@pytest.mark.parametrize("role", ["admin", "usuario"])
@pytest.mark.parametrize("export", [False, True])
def test_csv_and_paginated_queries_apply_same_ownership(role, export):
    session = Mock()
    session.scalar.return_value = 0
    session.scalars.return_value.all.return_value = []
    current = user(role)
    operation = pedido_service.listar_pedidos_para_exportar if export else pedido_service.listar_pedidos
    operation(session, current_user=current, cliente_id=9, estado="pendiente")
    statements = [session.scalars.call_args.args[0]]
    if not export:
        statements.append(session.scalar.call_args.args[0])
    for statement in statements:
        sql = str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
        assert "pedidos.cliente_id = 9" in sql
        assert "pedidos.estado = 'pendiente'" in sql
        if role == "usuario":
            assert "clientes.usuario_id = 17" in sql
            assert "EXISTS" in sql
        else:
            assert "clientes.usuario_id" not in sql
        assert ("LIMIT" not in sql) if export else True
