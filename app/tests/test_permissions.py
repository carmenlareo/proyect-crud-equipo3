"""Matriz HTTP: rechazos antes de modificar datos."""
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from app.api.dependencies import get_current_user, get_session
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario
from app.services.auth_service import create_access_token

ADMIN_ONLY = [
    ('GET', '/clientes/', None), ('GET', '/clientes/1', None),
    ('PATCH', '/clientes/1', {'activo': False}), ('DELETE', '/clientes/1', None),
    ('POST', '/productos/', {'nombre': 'Zapatilla Sol', 'precio': '25.00'}),
    ('PATCH', '/productos/1', {'activo': False}),
    ('POST', '/variantes/', {'producto_id': 1, 'talla': '38', 'color': 'negro'}),
    ('PATCH', '/variantes/1', {'activo': False}),
    ('POST', '/variantes/1/stock/reposiciones', {'cantidad': 1}),
    ('POST', '/variantes/1/stock/ajustes', {'cantidad': -1}),
]
AUTHENTICATED = ADMIN_ONLY + [
    ('POST', '/clientes/', {'nombre': 'Persona', 'email': 'persona@example.com'}),
    ('GET', '/clientes/me', None), ('GET', '/auth/me', None),
    ('GET', '/pedidos/', None), ('GET', '/pedidos/1', None),
    ('GET', '/pedidos/exportar', None),
    ('POST', '/pedidos/', {'cliente_id': 1, 'detalles': [{'variante_id': 1, 'cantidad': 1}]}),
    ('PATCH', '/pedidos/1/estado', {'estado': 'cancelado'}),
]


@pytest.fixture
def context():
    saved = app.dependency_overrides.copy()
    session = Mock()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, session
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


@pytest.mark.parametrize('method,path,payload', AUTHENTICATED)
def test_missing_token_is_401_before_database_access(context, method, path, payload):
    client, session = context
    response = client.request(method, path, json=payload)
    assert response.status_code == 401
    session.query.assert_not_called()
    session.add.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.parametrize('method,path,payload', ADMIN_ONLY)
def test_regular_user_cannot_perform_admin_operations(context, method, path, payload):
    client, session = context
    current = Usuario(id=17, nombre='Persona', email='persona@example.com',
                      rol='usuario', activo=True, password_hash='unused')
    app.dependency_overrides[get_current_user] = lambda: current
    response = client.request(method, path, json=payload)
    assert response.status_code == 403
    session.add.assert_not_called()
    session.commit.assert_not_called()
    session.get.assert_not_called()


@pytest.mark.parametrize('role', ['cliente', 'empleado', 'otro'])
def test_unsupported_role_never_grants_admin(context, role):
    client, session = context
    app.dependency_overrides[get_current_user] = lambda: Usuario(
        id=17, nombre='Persona', email='persona@example.com', rol=role, activo=True, password_hash='unused')
    assert client.patch('/productos/1', json={'activo': False}).status_code == 403
    session.commit.assert_not_called()


@pytest.mark.parametrize('account', [None, False])
def test_missing_or_inactive_account_cannot_use_signed_token(context, account):
    client, session = context
    session.query.return_value.filter.return_value.first.return_value = (
        None if account is None else Usuario(id=17, nombre='Persona', email='persona@example.com',
            rol='admin', activo=False, password_hash='unused'))
    token = create_access_token(17, 'admin')
    assert client.get('/auth/me', headers={'Authorization': 'Bearer '+token}).status_code == 401


@pytest.mark.parametrize('extra', [{'rol': 'admin'}, {'usuario_id': 99}, {'password_hash': 'fake'}])
def test_customer_input_cannot_assign_roles_or_ownership(context, extra):
    client, session = context
    app.dependency_overrides[get_current_user] = lambda: Usuario(id=17, nombre='Persona',
        email='persona@example.com', rol='usuario', activo=True, password_hash='unused')
    payload = {'nombre': 'Persona', 'email': 'persona@example.com', **extra}
    assert client.post('/clientes/', json=payload).status_code == 422
    session.add.assert_not_called()


def test_regular_user_cannot_register_customer_for_another_email(context):
    client, session = context
    app.dependency_overrides[get_current_user] = lambda: Usuario(id=17, nombre='Persona',
        email='persona@example.com', rol='usuario', activo=True, password_hash='unused')
    assert client.post('/clientes/', json={'nombre': 'Otra', 'email': 'otra@example.com'}).status_code == 403
    session.add.assert_not_called()


def test_swagger_documents_protected_operation_errors():
    schema = app.openapi()
    for path, method in [('/clientes/', 'get'), ('/productos/', 'post'),
                         ('/variantes/', 'post'), ('/pedidos/exportar', 'get')]:
        operation = schema['paths'][path][method]
        assert operation.get('security')
        assert '401' in operation['responses']
        assert '403' in operation['responses']
