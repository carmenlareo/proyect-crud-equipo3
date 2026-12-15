"""Altas propias, JWT, rol actual y cuenta inactiva en esquema aislado."""
from datetime import timedelta
from sqlalchemy import text

from app.api.dependencies import get_current_user
from app.main import app
from app.services.auth_service import create_access_token
from app.tests import test_http_postgres as infrastructure


class PermissionsPostgresTests(infrastructure.PostgresHttpTests):
    def account(self):
        with self.engine.begin() as conn:
            owner = conn.scalar(text("INSERT INTO usuarios(email,nombre,password_hash) "
                "VALUES ('persona@example.com','Persona','unused') RETURNING id"))
        app.dependency_overrides.pop(get_current_user, None)
        return owner, {'Authorization': 'Bearer '+create_access_token(owner, 'usuario')}

    def test_self_registration_links_only_new_customer(self):
        owner, headers = self.account()
        response = self.client.post('/clientes/', headers=headers, json={
            'nombre': 'Persona', 'email': 'persona@example.com'})
        self.assertEqual(response.status_code, 201)
        customer = response.json()['id']
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT usuario_id FROM clientes WHERE id=:id'), {'id': customer}), owner)
        self.assertEqual(self.client.get('/clientes/me', headers=headers).json()['id'], customer)
        self.assertEqual(self.client.post('/clientes/', headers=headers, json={
            'nombre': 'Duplicada', 'email': 'persona@example.com'}).status_code, 409)
        self.assertEqual(self.client.post('/clientes/', headers=headers, json={
            'nombre': 'Otra', 'email': 'otra@example.com'}).status_code, 403)

    def test_legacy_customer_is_never_claimed_by_duplicate_email(self):
        customer = self.customer('persona@example.com')
        _, headers = self.account()
        self.assertEqual(self.client.post('/clientes/', headers=headers, json={
            'nombre': 'Persona', 'email': 'persona@example.com'}).status_code, 409)
        with self.engine.connect() as conn:
            self.assertIsNone(conn.scalar(text('SELECT usuario_id FROM clientes WHERE id=:id'), {'id': customer}))
        self.assertEqual(self.client.get('/clientes/me', headers=headers).status_code, 404)

    def test_current_database_role_and_activity_override_token(self):
        owner, headers = self.account()
        forged_claim = {'Authorization': 'Bearer '+create_access_token(owner, 'admin')}
        self.assertEqual(self.client.get('/clientes/', headers=forged_claim).status_code, 403)
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE usuarios SET rol='admin' WHERE id=:id"), {'id': owner})
        self.assertEqual(self.client.get('/clientes/', headers=headers).status_code, 200)
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE usuarios SET activo=false WHERE id=:id'), {'id': owner})
        self.assertEqual(self.client.get('/clientes/', headers=headers).status_code, 401)

    def test_expired_and_invalid_tokens_are_rejected(self):
        owner, _ = self.account()
        for token in ('invalid', create_access_token(owner, 'usuario', timedelta(seconds=-1))):
            self.assertEqual(self.client.get('/auth/me', headers={'Authorization': 'Bearer '+token}).status_code, 401)
