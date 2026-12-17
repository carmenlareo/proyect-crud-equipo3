"""Pruebas de errores y sesiones sin abrir conexiones a PostgreSQL.

También se pueden ejecutar sin cargar conftest.py:
python -m unittest app.tests.test_http_errors -v
"""
import unittest
from unittest.mock import Mock, patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.modelos.usuario import Usuario
from app.utils.exceptions import ConflictoError, registrar_exception_handlers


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


class SessionCleanupTests(unittest.TestCase):
    def test_normal_completion_closes_without_committing(self):
        session = Mock()
        with patch('app.config.config.SessionLocal', return_value=session):
            dependency = get_db()
            self.assertIs(next(dependency), session)
            with self.assertRaises(StopIteration):
                next(dependency)
        session.close.assert_called_once()
        session.commit.assert_not_called()
        session.rollback.assert_not_called()

    def test_error_rolls_back_closes_and_preserves_exception(self):
        session = Mock()
        error = RuntimeError('detalle privado simulado')
        with patch('app.config.config.SessionLocal', return_value=session):
            dependency = get_db()
            next(dependency)
            with self.assertRaises(RuntimeError) as caught:
                dependency.throw(error)
        self.assertIs(caught.exception, error)
        session.rollback.assert_called_once()
        session.close.assert_called_once()

    def test_conflict_also_rolls_back_and_closes(self):
        session = Mock()
        with patch('app.config.config.SessionLocal', return_value=session):
            dependency = get_db()
            next(dependency)
            with self.assertRaises(ConflictoError):
                dependency.throw(ConflictoError('Conflicto previsto'))
        session.rollback.assert_called_once()
        session.close.assert_called_once()

    def test_close_runs_even_if_rollback_fails(self):
        session = Mock()
        session.rollback.side_effect = RuntimeError('fallo de rollback')
        with patch('app.config.config.SessionLocal', return_value=session):
            dependency = get_db()
            next(dependency)
            with self.assertRaises(RuntimeError):
                dependency.throw(ValueError('fallo inicial'))
        session.close.assert_called_once()


class ErrorResponseTests(unittest.TestCase):
    def request_failure(self, error):
        # Rutas exclusivas de esta app de prueba; no se añaden a la API real.
        application = FastAPI()
        registrar_exception_handlers(application)

        @application.get('/fallo')
        def fail(db=Depends(get_db)):
            raise error

        session = Mock()
        with patch('app.config.config.SessionLocal', return_value=session):
            with patch('app.utils.exceptions.logger.exception') as log:
                with TestClient(application, raise_server_exceptions=False) as client:
                    response = client.get('/fallo?token=secreto-ficticio')
        session.rollback.assert_called_once()
        session.close.assert_called_once()
        return response, log

    def test_unexpected_error_is_generic_json(self):
        response, log = self.request_failure(RuntimeError('password=secreto-ficticio'))
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {'detail':'Error interno del servidor'})
        self.assertNotIn('secreto-ficticio',response.text)
        self.assertNotIn('RuntimeError',response.text)
        log.assert_called_once_with('Error inesperado en la API')

    def test_database_error_hides_private_details(self):
        response, log = self.request_failure(SQLAlchemyError('conexion password=secreto-ficticio'))
        self.assertEqual(response.status_code,500)
        self.assertEqual(response.json(), {'detail':'Error interno al operar con la base de datos'})
        self.assertNotIn('secreto-ficticio',response.text)
        log.assert_called_once_with('Error de base de datos en la API')

    def test_conflict_remains_409(self):
        response, log = self.request_failure(ConflictoError('Email duplicado'))
        self.assertEqual(response.status_code,409)
        self.assertEqual(response.json(), {'detail':'Email duplicado'})
        log.assert_not_called()


class ApiErrorContractTests(unittest.TestCase):
    def setUp(self):
        from app.main import app
        self.app = app
        self.saved = app.dependency_overrides.copy()
        self.session = Mock()
        self.session.get.return_value = None
        self.session.execute.return_value.scalar_one_or_none.return_value = None
        self.admin = _admin_user()
        self.app.dependency_overrides[get_db] = lambda: self.session
        self.app.dependency_overrides[get_current_user] = lambda: self.admin
        self.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()
        self.app.dependency_overrides.update(self.saved)

    def test_regular_user_cannot_create_producto(self):
        regular = _regular_user()
        self.app.dependency_overrides[get_current_user] = lambda: regular
        response = self.client.post('/productos/', json={'nombre': 'Modelo', 'precio': 10})
        self.assertEqual(response.status_code, 403)
        self.session.add.assert_not_called()
        self.session.commit.assert_not_called()

    def test_missing_resources_return_404(self):
        for resource in ('clientes','productos','variantes','pedidos'):
            with self.subTest(resource=resource):
                response = self.client.get('/'+resource+'/999')
                self.assertEqual(response.status_code,404)
                self.assertIsInstance(response.json()['detail'],str)

    def test_missing_order_customer_returns_404(self):
        response = self.client.post('/pedidos/',json={
            'cliente_id':999,'detalles':[{'variante_id':1,'cantidad':1}]})
        self.assertEqual(response.status_code,404)

    def test_insufficient_stock_returns_409(self):
        from types import SimpleNamespace
        self.session.get.return_value = SimpleNamespace(activo=True)
        self.session.scalar.return_value = SimpleNamespace(
            activo=True,producto=SimpleNamespace(activo=True),stock=0,sku='SOL-38-NEG')
        response = self.client.post('/pedidos/',json={
            'cliente_id':1,'detalles':[{'variante_id':1,'cantidad':2}]})
        self.assertEqual(response.status_code,409)
        self.assertIn('Stock insuficiente',response.json()['detail'])
        self.session.rollback.assert_called_once()
        self.session.commit.assert_not_called()

    def test_invalid_input_returns_422_without_echo(self):
        for path,payload in [
            ('/clientes/',{'nombre':'Persona','email':'correo-privado-invalido'}),
            ('/productos/',{'nombre':'Modelo','precio':-1}),
            ('/pedidos/',{'cliente_id':1,'detalles':[]}),
        ]:
            with self.subTest(path=path):
                response = self.client.post(path,json=payload)
                self.assertEqual(response.status_code,422)
                for error in response.json()['detail']:
                    self.assertEqual(set(error),{'loc','type','msg'})
                self.assertNotIn('correo-privado-invalido',response.text)
        self.session.commit.assert_not_called()

    def test_programming_errors_are_not_400_or_404(self):
        for error in (ValueError('token=privado-ficticio'),KeyError('privado-ficticio')):
            with self.subTest(kind=type(error).__name__):
                with patch('app.services.cliente_service.obtener_cliente',side_effect=error):
                    with patch('app.utils.exceptions.logger.exception'):
                        response = self.client.get('/clientes/1')
                self.assertEqual(response.status_code,500)
                self.assertEqual(response.json(),{'detail':'Error interno del servidor'})
                self.assertNotIn('privado-ficticio',response.text)

    def test_unique_and_reference_conflicts_are_generic_409(self):
        from sqlalchemy.exc import IntegrityError
        for state in ('23505','23503'):
            with self.subTest(state=state):
                original=Exception('password=privado-ficticio')
                original.sqlstate=state
                error=IntegrityError('SQL privado',{},original)
                with patch('app.services.producto_service.crear_producto',side_effect=error):
                    response=self.client.post('/productos/',json={'nombre':'Modelo','precio':10})
                self.assertEqual(response.status_code,409)
                self.assertNotIn('privado-ficticio',response.text)

    def test_swagger_documents_error_responses(self):
        response=self.client.get('/openapi.json')
        self.assertEqual(response.status_code,200)
        responses=response.json()['paths']['/clientes/']['post']['responses']
        self.assertTrue({'404','409','422','500'}.issubset(responses))


if __name__ == '__main__':
    unittest.main()