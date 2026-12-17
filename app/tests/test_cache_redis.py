"""Pruebas opt-in con Redis local aislado; nunca FLUSHDB/FLUSHALL."""
import os
import socket
from time import monotonic, sleep
import unittest
from urllib.parse import urlsplit
from uuid import uuid4

from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.config.cache import CacheSettings
from app.services.cache import CacheRead, create_cache


@unittest.skipUnless(os.environ.get('RUN_REDIS_TESTS')=='1', 'Requiere Redis local y activación explícita')
class RedisCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url=os.environ.get('CACHE_TEST_REDIS_URL','')
        if urlsplit(url).hostname not in ('127.0.0.1','localhost','::1'):
            raise RuntimeError('Las pruebas requieren URL explícita de Redis local')
        cls.config=CacheSettings(_env_file=None,CACHE_ENABLED=True,CACHE_REDIS_URL=url,
                                 CACHE_NAMESPACE='equipo3:test:'+uuid4().hex)
        cls.raw=Redis.from_url(url,decode_responses=True,socket_connect_timeout=1,
                              socket_timeout=1,retry=Retry(NoBackoff(),0),protocol=2)
        cls.addClassCleanup(cls.raw.close)
        try:
            cls.raw.ping()
        except Exception:
            raise RuntimeError('Redis local de pruebas no disponible') from None
        cls.cache=create_cache(cls.config)
        cls.addClassCleanup(cls.cache.close)

    def setUp(self):
        self.keys=[]

    def tearDown(self):
        if self.keys:
            self.raw.delete(*self.keys)

    def key(self,name):
        key=self.cache.key('prueba',{'test':self._testMethodName,'name':name})
        self.keys.append(key)
        return key

    def test_json_and_stored_null_are_distinct_from_missing(self):
        key=self.key('contenido')
        self.assertEqual(self.cache.get_json(key),CacheRead(False))
        self.assertTrue(self.cache.set_json(key,{'precio':'49.90','color':'negro','texto':'ñ'}))
        self.assertEqual(self.cache.get_json(key).value,{'precio':'49.90','color':'negro','texto':'ñ'})
        self.assertTrue(self.cache.set_json(key,None))
        self.assertEqual(self.cache.get_json(key),CacheRead(True,None))

    def test_redis_really_expires_the_key(self):
        key=self.key('ttl')
        self.assertTrue(self.cache.set_json(key,{'temporal':True},ttl=1))
        self.assertIn(self.raw.ttl(key),(0,1))
        deadline=monotonic()+3
        while self.cache.get_json(key).hit and monotonic()<deadline:
            sleep(0.05)
        self.assertFalse(self.cache.get_json(key).hit)
        self.assertEqual(self.raw.exists(key),0)

    def test_two_independent_clients_share_the_same_cache(self):
        key=self.key('compartido')
        other=create_cache(self.config)
        try:
            self.assertTrue(self.cache.set_json(key,['Sol','Terra','Luna']))
            self.assertEqual(other.get_json(key).value,['Sol','Terra','Luna'])
        finally:
            other.close()

    def test_delete_is_scoped_to_one_key(self):
        first=self.key('uno')
        second=self.key('dos')
        self.cache.set_json(first,1)
        self.cache.set_json(second,2)
        self.assertTrue(self.cache.delete(first))
        self.assertFalse(self.cache.get_json(first).hit)
        self.assertEqual(self.cache.get_json(second).value,2)

    def test_corrupt_content_is_a_miss(self):
        key=self.key('roto')
        self.raw.set(key,'{JSON incorrecto',ex=5)
        self.assertFalse(self.cache.get_json(key).hit)

    def test_real_unavailable_port_does_not_raise_to_caller(self):
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1',0))
            port=reservation.getsockname()[1]  # Reservado pero sin listen: no hay Redis.
            cache=create_cache(CacheSettings(_env_file=None,CACHE_ENABLED=True,
                CACHE_REDIS_URL=f'redis://127.0.0.1:{port}/0',
                CACHE_CONNECT_TIMEOUT=0.1,CACHE_SOCKET_TIMEOUT=0.1))
            try:
                key=cache.key('prueba')
                self.assertFalse(cache.ping())
                self.assertFalse(cache.get_json(key).hit)
                self.assertFalse(cache.set_json(key,{}))
                self.assertFalse(cache.delete(key))
            finally:
                cache.close()
