"""Opt-in PostgreSQL checks isolated in a fresh schema of zapateria_test.

RUN_HTTP_POSTGRES=1 python -m unittest app.tests.test_http_postgres -v
Uses no conftest.py; never drops a database or cleans existing schemas.
"""
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.modelos.usuario import Usuario
from app.config.settings import settings
from app.main import app


@unittest.skipUnless(os.environ.get('RUN_HTTP_POSTGRES')=='1','Pruebas PostgreSQL requieren activacion explicita')
class PostgresHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if settings.DB_HOST not in ('localhost','127.0.0.1','::1'):
            raise RuntimeError('Solo se permite PostgreSQL local')
        cls.args=dict(host=settings.DB_HOST,port=settings.DB_PORT,user=settings.DB_USER,
                      password=settings.DB_PASSWORD,connect_timeout=5)
        cls.schema='http_errors_'+uuid4().hex
        cls.created=False
        cls.engine=None
        cls.addClassCleanup(cls.cleanup_schema)
        with psycopg.connect(**cls.args,dbname='postgres',autocommit=True) as conn:
            exists=conn.execute('SELECT 1 FROM pg_database WHERE datname=%s',('zapateria_test',)).fetchone()
            if not exists:
                conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier('zapateria_test')))
        with psycopg.connect(**cls.args,dbname='zapateria_test',autocommit=True) as conn:
            if conn.execute('SELECT current_database()').fetchone()[0]!='zapateria_test':
                raise RuntimeError('Destino de pruebas incorrecto')
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(cls.schema)))
            cls.created=True
            conn.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(cls.schema)))
            database_dir=Path(__file__).resolve().parents[2]/'database'
            for filename in ('001_esquema.sql', '004_usuarios.sql', '005_sqlcliente_usuario.sql', '006_cache_catalogo.sql'):
                conn.execute((database_dir/filename).read_text(encoding='utf-8'),prepare=False)
        url=URL.create('postgresql+psycopg',username=settings.DB_USER,password=settings.DB_PASSWORD,
                       host=settings.DB_HOST,port=settings.DB_PORT,database='zapateria_test')
        cls.engine=create_engine(url,echo=False,hide_parameters=True,poolclass=NullPool,
                                 connect_args={'options':'-c search_path='+cls.schema})
        cls.factory=sessionmaker(bind=cls.engine,expire_on_commit=False,autoflush=False)

    @classmethod
    def cleanup_schema(cls):
        if cls.engine is not None:
            cls.engine.dispose()
        if cls.created:
            with psycopg.connect(**cls.args,dbname='zapateria_test',autocommit=True) as conn:
                if conn.execute('SELECT current_database()').fetchone()[0]!='zapateria_test':
                    raise RuntimeError('Destino de limpieza incorrecto')
                # Only this run's generated schema. Existing public tables are untouched.
                conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(cls.schema)))

    def setUp(self):
        with self.engine.begin() as conn:
            self.assertEqual(conn.execute(text('SELECT current_database(),current_schema()')).one(),('zapateria_test',self.schema))
            for table in ('detalles_pedido','pedidos','variantes','productos','clientes','usuarios'):
                conn.execute(text('DELETE FROM '+table))
        # Business-rule checks use a synthetic administrator. Tests of real
        # authentication must remove this override explicitly.
        self.saved_overrides=app.dependency_overrides.copy()
        self.addCleanup(self.restore_overrides)
        admin=Usuario(id=1, email='admin.test@example.com', nombre='Admin Test',
                      password_hash='unused', rol='admin', activo=True)
        app.dependency_overrides[get_current_user]=lambda: admin
        self.patch=patch('app.config.config.SessionLocal',self.factory)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.client=TestClient(app,raise_server_exceptions=False)
        self.client.__enter__()
        self.addCleanup(lambda:self.client.__exit__(None,None,None))

    def restore_overrides(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.saved_overrides)

    def customer(self,email='prueba@example.com'):
        response=self.client.post('/clientes/',json={'nombre':'Persona ficticia','email':email})
        self.assertEqual(response.status_code,201)
        return response.json()['id']

    def test_create_duplicate_email_and_recover_session(self):
        first=self.customer()
        response=self.client.post('/clientes/',json={'nombre':'Otra persona','email':'prueba@example.com'})
        self.assertEqual(response.status_code,409)
        self.assertEqual(response.json(),{'detail':'Ya existe un cliente con ese email'})
        self.assertNotIn('INSERT',response.text)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM clientes')),1)
        self.assertEqual(self.client.get(f'/clientes/{first}').status_code,200)
        self.customer('posterior@example.com')

    def test_update_duplicate_email_rolls_back(self):
        self.customer()
        second=self.customer('segundo@example.com')
        response=self.client.patch(f'/clientes/{second}',json={'email':'prueba@example.com'})
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.client.get(f'/clientes/{second}').json()['email'],'segundo@example.com')

    def test_all_missing_resources_return_404(self):
        for resource in ('clientes','productos','variantes','pedidos'):
            with self.subTest(resource=resource):
                self.assertEqual(self.client.get('/'+resource+'/999999').status_code,404)

    def test_missing_reference_is_404(self):
        response=self.client.post('/variantes/',json={'producto_id':999999,'talla':'38','color':'negro','stock':1})
        self.assertEqual(response.status_code,404)

    def test_duplicate_variant_is_409_and_sku_survives(self):
        with self.engine.begin() as conn:
            product=conn.scalar(text("INSERT INTO productos(nombre,precio) VALUES ('Zapatilla Sol',10) RETURNING id"))
        payload={'producto_id':product,'talla':'38','color':'negro','stock':2}
        self.assertEqual(self.client.post('/variantes/',json=payload).status_code,201)
        response=self.client.post('/variantes/',json=payload)
        self.assertEqual(response.status_code,409)
        self.assertNotIn('SQL',response.text)
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text('SELECT sku,stock FROM variantes')).one(),('SOL-38-NEG',2))

    def test_insufficient_stock_rolls_back_order(self):
        customer=self.customer()
        with self.engine.begin() as conn:
            product=conn.scalar(text("INSERT INTO productos(nombre,precio) VALUES ('Zapatilla Sol',10) RETURNING id"))
            variant=conn.scalar(text("INSERT INTO variantes(producto_id,talla,color,stock) VALUES (:p,'38','negro',1) RETURNING id"),{'p':product})
        response=self.client.post('/pedidos/',json={'cliente_id':customer,'detalles':[{'variante_id':variant,'cantidad':2}]})
        self.assertEqual(response.status_code,409)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM pedidos')),0)
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM detalles_pedido')),0)
            self.assertEqual(conn.scalar(text('SELECT stock FROM variantes WHERE id=:v'),{'v':variant}),1)

    def test_invalid_input_is_422_without_insertion(self):
        response=self.client.post('/clientes/',json={'nombre':'Privado','email':'email-privado-invalido'})
        self.assertEqual(response.status_code,422)
        self.assertNotIn('email-privado-invalido',response.text)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM clientes')),0)


if __name__=='__main__':
    unittest.main()
