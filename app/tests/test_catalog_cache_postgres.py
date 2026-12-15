"""Catálogo HTTP + revisión transaccional + Redis opcional temporal."""
import json
import os
from time import sleep
from unittest.mock import patch
from uuid import uuid4

from pydantic import TypeAdapter
from redis import Redis
from redis.exceptions import ConnectionError
from sqlalchemy import event, text

from app.config.cache import CacheSettings
from app.main import app
from app.schemas.producto import ProductoOut
from app.services.cache import create_cache
from app.services.catalog_cache import CatalogCache
from app.tests.test_cache import MemoryRedis
from app.tests import test_http_postgres as infrastructure


class ControlledStore:
    def __init__(self):
        url = os.environ.get('CACHE_TEST_REDIS_URL')
        if url and not url.startswith(('redis://127.0.0.1:', 'redis://localhost:')):
            raise RuntimeError('Redis de pruebas debe ser local')
        self.real = bool(url)
        self.inner = Redis.from_url(url, decode_responses=True, socket_timeout=1,
            socket_connect_timeout=1) if url else MemoryRedis()
        self.offline = False
        self.delete_failure = False
        self.keys = set()

    def get(self, key):
        if self.offline:
            raise ConnectionError('simulated outage')
        return self.inner.get(key)

    def set(self, key, value, *, ex):
        if self.offline:
            raise ConnectionError('simulated outage')
        self.keys.add(key)
        return self.inner.set(key, value, ex=ex)

    def delete(self, key):
        if self.offline or self.delete_failure:
            raise ConnectionError('simulated invalidation failure')
        return self.inner.delete(key)

    def close(self):
        if self.real:
            for key in self.keys:
                self.inner.delete(key)
        self.inner.close()


class CatalogCachePostgresTests(infrastructure.PostgresHttpTests):
    def setUp(self):
        super().setUp()
        self.store = ControlledStore()
        self.manager = CatalogCache(create_cache(CacheSettings(_env_file=None, CACHE_ENABLED=True,
            CACHE_NAMESPACE='equipo3:test:'+uuid4().hex, CACHE_TTL_SECONDS=2), client=self.store))
        old = app.state.catalog_cache
        self.addCleanup(setattr, app.state, 'catalog_cache', old)
        app.state.catalog_cache = self.manager
        self.addCleanup(self.manager.close)

    def prepare(self):
        customer = self.customer()
        product = self.client.post('/productos/', json={'nombre':'Zapatilla Sol','precio':'25.00'}).json()['id']
        variant = self.client.post('/variantes/', json={'producto_id':product,'talla':'38','color':'negro','stock':5}).json()['id']
        return customer, product, variant

    def stock(self, variant):
        response = self.client.get(f'/variantes/{variant}')
        self.assertEqual(response.status_code, 200)
        return response.json()['stock']

    def revision(self):
        with self.engine.connect() as conn:
            return conn.scalar(text('SELECT revision FROM cache_catalogo_revision WHERE id=1'))

    def test_price_creation_state_and_filters_invalidate(self):
        _, product, variant = self.prepare()
        first = self.client.get('/productos/').json()
        self.assertEqual(first[0]['precio'], '25.00')
        self.assertEqual(self.client.patch(f'/productos/{product}',json={'precio':'30.00'}).status_code, 200)
        self.assertEqual(self.client.get('/productos/').json()[0]['precio'], '30.00')
        self.assertEqual(len(self.client.get('/variantes/',params={'disponible':True}).json()),1)
        self.assertEqual(self.client.patch(f'/productos/{product}',json={'activo':False}).status_code,200)
        self.assertEqual(self.client.get('/variantes/',params={'disponible':True}).json(),[])
        self.assertEqual(len(self.client.get('/variantes/',params={'disponible':False}).json()),1)
        self.assertEqual(self.client.patch(f'/productos/{product}',json={'activo':True}).status_code,200)
        self.assertEqual(self.client.patch(f'/variantes/{variant}',json={'activo':False}).status_code,200)
        self.assertEqual(self.client.get('/variantes/',params={'disponible':True}).json(),[])
        self.assertEqual(self.client.patch(f'/variantes/{variant}',json={'activo':True}).status_code,200)
        self.assertEqual(len(self.client.get('/variantes/',params={'disponible':True,'skip':1}).json()),0)
        self.assertEqual(len(self.client.get('/variantes/',params={'disponible':True,'skip':0}).json()),1)
        self.client.get('/productos/')
        self.assertEqual(self.client.post('/productos/',json={'nombre':'Bota Luna','precio':'50.00'}).status_code,201)
        self.assertEqual(len(self.client.get('/productos/').json()),2)

    def test_stock_order_and_cancellation_invalidate_even_if_delete_fails(self):
        customer, _, variant = self.prepare()
        self.assertEqual(self.stock(variant),5)
        self.store.delete_failure = True
        self.assertEqual(self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':2}).status_code,200)
        self.assertEqual(self.stock(variant),7)
        self.assertEqual(self.client.post(f'/variantes/{variant}/stock/ajustes',json={'cantidad':-1}).status_code,200)
        self.assertEqual(self.stock(variant),6)
        response = self.client.post('/pedidos/',json={'cliente_id':customer,'detalles':[{'variante_id':variant,'cantidad':2}]})
        self.assertEqual(response.status_code,201)
        self.assertEqual(self.stock(variant),4)
        self.assertEqual(self.client.patch(f"/pedidos/{response.json()['id']}/estado",json={'estado':'cancelado'}).status_code,200)
        self.assertEqual(self.stock(variant),6)
        self.assertEqual(self.client.patch(f"/pedidos/{response.json()['id']}/estado",json={'estado':'cancelado'}).status_code,200)
        self.assertEqual(self.stock(variant),6)

    def test_outage_recovery_and_stale_purchase(self):
        customer, _, variant = self.prepare()
        self.assertEqual(self.stock(variant),5)
        self.store.offline = True
        self.assertEqual(self.client.post(f'/variantes/{variant}/stock/ajustes',json={'cantidad':-5}).status_code,200)
        self.assertEqual(self.stock(variant),0)
        response = self.client.post('/pedidos/',json={'cliente_id':customer,'detalles':[{'variante_id':variant,'cantidad':1}]})
        self.assertEqual(response.status_code,409)
        self.store.offline = False
        self.assertEqual(self.stock(variant),0)

    def test_rollback_does_not_publish_revision_or_change_cache(self):
        _, _, variant = self.prepare()
        self.assertEqual(self.stock(variant),5)
        revision = self.revision()
        with self.engine.connect() as conn:
            transaction = conn.begin()
            conn.execute(text('UPDATE variantes SET stock=1 WHERE id=:id'),{'id':variant})
            self.assertEqual(self.stock(variant),5)
            transaction.rollback()
        self.assertEqual(self.revision(),revision)
        self.assertEqual(self.stock(variant),5)
        with patch('app.services.variante_service.Session.commit', side_effect=RuntimeError('commit failure')):
            response = self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1})
        self.assertEqual(response.status_code,500)
        self.assertEqual(self.revision(),revision)
        self.assertEqual(self.stock(variant),5)

    def test_expiration_and_query_measurement(self):
        self.prepare()
        statements = []
        def capture(conn,cursor,statement,parameters,context,executemany):
            if statement.lstrip().upper().startswith('SELECT'):
                statements.append(statement)
        event.listen(self.engine,'before_cursor_execute',capture)
        self.addCleanup(event.remove,self.engine,'before_cursor_execute',capture)
        app.state.catalog_cache = None
        self.assertEqual(self.client.get('/productos/').status_code,200)
        self.assertEqual(self.client.get('/productos/').status_code,200)
        baseline = list(statements)
        statements.clear()
        app.state.catalog_cache = self.manager
        self.assertEqual(self.client.get('/productos/').status_code,200)
        self.assertEqual(self.client.get('/productos/').status_code,200)
        cached = list(statements)
        def catalog_queries(items):
            return sum('FROM productos' in item for item in items)
        self.assertEqual(catalog_queries(baseline),2)
        self.assertEqual(catalog_queries(cached),1)
        self.assertEqual(sum('FROM cache_catalogo_revision' in item for item in cached),2)
        print('CACHE_QUERY_MEASUREMENT: '+json.dumps({'baseline_catalog_selects':2,
            'cached_catalog_selects':1,'baseline_total_selects':len(baseline),
            'cached_total_selects':len(cached),'requests':2,'redis_real':self.store.real}))
        if self.store.real:
            sleep(2.1)
        else:
            self.store.inner.now += 2
        self.client.get('/productos/')
        self.assertEqual(catalog_queries(statements),2)

    def test_missing_resource_is_not_stale_after_creation(self):
        _, product, _ = self.prepare()
        with self.engine.connect() as conn:
            next_id = conn.scalar(text("SELECT last_value+1 FROM variantes_id_seq"))
        self.assertEqual(self.client.get(f'/variantes/{next_id}').status_code,404)
        response = self.client.post('/variantes/',json={'producto_id':product,'talla':'39','color':'rojo','stock':2})
        self.assertEqual(response.status_code,201)
        self.assertEqual(response.json()['id'],next_id)
        self.assertEqual(self.stock(next_id),2)

    def test_sku_product_detail_and_public_scope_do_not_cache_private_data(self):
        _, product, variant = self.prepare()
        self.assertEqual(self.client.get(f'/productos/{product}').status_code,200)
        self.assertEqual(self.client.get('/variantes/sku/SOL-38-NEG').json()['stock'],5)
        self.assertEqual(self.client.post(f'/variantes/{variant}/stock/ajustes',json={'cantidad':-1}).status_code,200)
        self.assertEqual(self.client.get('/variantes/sku/SOL-38-NEG').json()['stock'],4)
        from app.api.dependencies import get_current_user
        app.dependency_overrides.pop(get_current_user, None)
        self.assertEqual(self.client.get(f'/productos/{product}').status_code,200)
        before = set(self.store.keys)
        self.assertEqual(self.client.get('/clientes/').status_code,401)
        self.assertEqual(self.client.get('/pedidos/exportar').status_code,401)
        self.assertEqual(set(self.store.keys),before)
