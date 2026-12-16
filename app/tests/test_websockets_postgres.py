"""Opt-in PostgreSQL aislado + Redis local temporal + JWT + WebSocket."""
import asyncio
import http.client
import json
from contextlib import contextmanager
from datetime import timedelta
import os
from pathlib import Path
import socket as network_socket
import subprocess
import sys
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from pydantic import SecretStr
from redis.exceptions import ConnectionError
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from app.config.cache import CacheSettings
from app.config.events import EventSettings
from app.main import app
from app.services.auth_service import create_access_token
from app.services.events import EventHub, EventNotice
from app.tests import test_http_postgres as infrastructure

ORIGIN = {'origin':'http://localhost:8000'}


@unittest.skipUnless(os.environ.get('RUN_REDIS_TESTS') == '1' and os.environ.get('CACHE_TEST_REDIS_URL'),
                     'Requiere Redis local explícito y PostgreSQL aislado')
class WebsocketPostgresTests(infrastructure.PostgresHttpTests):
    def setUp(self):
        super().setUp()
        url = os.environ['CACHE_TEST_REDIS_URL']
        if not url.startswith(('redis://127.0.0.1:', 'redis://localhost:')):
            raise RuntimeError('Solo Redis local de pruebas')
        with self.engine.connect() as conn:
            self.incarnation = conn.scalar(text('SELECT incarnation::text FROM cache_catalogo_revision WHERE id=1'))
        self.cache_settings = CacheSettings(_env_file=None, CACHE_REDIS_URL=SecretStr(url))
        self.event_settings = EventSettings(_env_file=None, WS_ENABLED=True, WS_HEARTBEAT_SECONDS=.2, WS_AUTH_TIMEOUT=1)
        self.hub = EventHub(self.event_settings, self.cache_settings, self.incarnation)
        self.old = app.state.events
        app.state.events = self.hub
        self.addCleanup(self.close_hub)
        self.client.portal.call(self.hub.start)
        self.wait_available(self.hub)

    def close_hub(self):
        self.client.portal.call(self.hub.close)
        app.state.events = self.old

    def wait_available(self, hub):
        deadline = monotonic()+4
        while not hub.available:
            if monotonic() >= deadline:
                self.fail('Redis no disponible para el canal')
            sleep(.01)

    def prepare(self):
        users, customers = [], []
        with self.engine.begin() as conn:
            for name, role in (('ana','usuario'),('bea','usuario'),('admin','admin')):
                owner = conn.scalar(text("INSERT INTO usuarios(email,nombre,password_hash,rol) "
                    "VALUES (:email,:name,'unused',:role) RETURNING id"),
                    {'email':name+'@example.com','name':name,'role':role})
                customer = conn.scalar(text("INSERT INTO clientes(email,nombre,usuario_id) "
                    "VALUES (:email,:name,:owner) RETURNING id"),
                    {'email':name+'@example.com','name':name,'owner':owner})
                users.append((owner,role))
                customers.append(customer)
        product = self.client.post('/productos/',json={'nombre':'Zapatilla Sol','precio':'25.00'}).json()['id']
        variant = self.client.post('/variantes/',json={'producto_id':product,'talla':'38','color':'negro','stock':10}).json()['id']
        return users, customers, variant

    @contextmanager
    def connection(self, user):
        token = create_access_token(user[0],user[1])
        with self.client.websocket_connect('/ws/events',headers=ORIGIN) as socket:
            socket.send_json({'type':'authenticate','access_token':token})
            self.assertEqual(socket.receive_json()['type'],'ready')
            yield socket

    def until(self, socket, event_type):
        seen=[]
        for _ in range(25):
            message=socket.receive_json()
            seen.append(message)
            if message['type']==event_type:
                return message,seen
        self.fail('No llegó el aviso esperado')

    def test_confirmed_stock_reaches_two_clients(self):
        users,_,variant=self.prepare()
        with self.connection(users[0]) as first,self.connection(users[1]) as second:
            response=self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1})
            self.assertEqual(response.status_code,200)
            for socket in (first,second):
                notice,_=self.until(socket,'stock.changed')
                self.assertEqual(notice,{'type':'stock.changed','variante_id':variant})
            with self.engine.connect() as conn:
                self.assertEqual(conn.scalar(text('SELECT stock FROM variantes WHERE id=:id'),{'id':variant}),11)
        self.assertEqual(len(self.hub._subscriptions),0)

    def test_order_is_delivered_only_to_owner_and_admin(self):
        users,customers,variant=self.prepare()
        with self.connection(users[0]) as owner,self.connection(users[1]) as stranger,self.connection(users[2]) as admin:
            response=self.client.post('/pedidos/',json={'cliente_id':customers[0],
                'detalles':[{'variante_id':variant,'cantidad':1}]})
            self.assertEqual(response.status_code,201)
            order=response.json()['id']
            for socket in (owner,admin):
                notice,_=self.until(socket,'pedido.changed')
                self.assertEqual(notice['pedido_id'],order)
            _,stranger_frames=self.until(stranger,'heartbeat')
            self.assertFalse(any(frame['type']=='pedido.changed' for frame in stranger_frames))
            with self.engine.begin() as conn:
                conn.execute(text("UPDATE usuarios SET rol='usuario' WHERE id=:id"),{'id':users[2][0]})
            response=self.client.patch(f'/pedidos/{order}/estado',json={'estado':'completado'})
            self.assertEqual(response.status_code,200)
            _,admin_frames=self.until(admin,'heartbeat')
            self.assertFalse(any(frame['type']=='pedido.changed' for frame in admin_frames))

    def test_commit_failure_sends_no_event_and_recovery_works(self):
        users,_,variant=self.prepare()
        with self.connection(users[0]) as socket:
            with patch('app.services.variante_service.Session.commit',side_effect=RuntimeError('test commit failure')):
                response=self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1})
            self.assertEqual(response.status_code,500)
            _,frames=self.until(socket,'heartbeat')
            self.assertFalse(any(frame['type']=='stock.changed' for frame in frames))
            with self.engine.connect() as conn:
                self.assertEqual(conn.scalar(text('SELECT stock FROM variantes WHERE id=:id'),{'id':variant}),10)
            self.assertEqual(self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1}).status_code,200)
            self.until(socket,'stock.changed')

    def test_publish_failure_does_not_undo_confirmed_stock(self):
        users,_,variant=self.prepare()
        with self.connection(users[0]) as socket:
            with patch.object(self.hub._publisher,'publish',side_effect=ConnectionError('private-url')):
                response=self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['stock'],11)
            heartbeat,_=self.until(socket,'heartbeat')
            self.assertTrue(heartbeat['resync_required'])
            self.assertEqual(self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1}).status_code,200)
            self.until(socket,'stock.changed')

    def test_cancellation_repetition_does_not_emit_new_stock_change(self):
        users,customers,variant=self.prepare()
        response=self.client.post('/pedidos/',json={'cliente_id':customers[0],
            'detalles':[{'variante_id':variant,'cantidad':2}]})
        order=response.json()['id']
        with self.connection(users[0]) as socket:
            self.assertEqual(self.client.patch(f'/pedidos/{order}/estado',json={'estado':'cancelado'}).status_code,200)
            self.until(socket,'stock.changed')
            self.until(socket,'heartbeat')
            self.assertEqual(self.client.patch(f'/pedidos/{order}/estado',json={'estado':'cancelado'}).status_code,200)
            _,frames=self.until(socket,'heartbeat')
            self.assertFalse(any(frame['type'] in ('stock.changed','pedido.changed') for frame in frames))

    def test_inactive_and_expired_accounts_and_mid_connection_revocation(self):
        users,_,_=self.prepare()
        token=create_access_token(users[0][0],'usuario',timedelta(seconds=-1))
        with self.client.websocket_connect('/ws/events',headers=ORIGIN) as socket:
            socket.send_json({'type':'authenticate','access_token':token})
            with self.assertRaises(WebSocketDisconnect):
                socket.receive_json()
        with self.connection(users[0]) as socket:
            with self.engine.begin() as conn:
                conn.execute(text('UPDATE usuarios SET activo=false WHERE id=:id'),{'id':users[0][0]})
            for _ in range(10):
                try:
                    socket.receive_json()
                except WebSocketDisconnect as error:
                    self.assertEqual(error.code,1008)
                    break
            else:
                self.fail('La cuenta inactiva mantuvo el canal')

    def test_two_independent_hubs_share_redis_channel(self):
        self.prepare()
        other=EventHub(self.event_settings,self.cache_settings,self.incarnation)
        self.client.portal.call(other.start)
        try:
            self.wait_available(other)
            sub=self.client.portal.call(other.subscribe)
            self.hub.publish(EventNotice(type='stock.changed',id=7))
            async def receive():
                while True:
                    notice=await asyncio.wait_for(sub.queue.get(),3)
                    if notice is not None:
                        return notice
            notice=self.client.portal.call(receive)
            self.assertEqual(notice,EventNotice(type='stock.changed',id=7))
        finally:
            self.client.portal.call(other.close)

    def test_subscriber_reconnect_requests_resync(self):
        users,_,variant=self.prepare()
        with self.connection(users[0]) as socket:
            clients=self.hub._publisher.client_list(_type='pubsub')
            owned=[item for item in clients if item.get('name')==self.hub.client_name]
            self.assertEqual(len(owned),1)
            self.hub._publisher.execute_command('CLIENT','KILL','ID',owned[0]['id'])
            self.until(socket,'resync')
            deadline=monotonic()+4
            while True:
                restored=[item for item in self.hub._publisher.client_list(_type='pubsub')
                          if item.get('name')==self.hub.client_name and item['id']!=owned[0]['id']]
                if restored:
                    break
                if monotonic()>deadline:
                    self.fail('No se recuperó la suscripción')
                sleep(.02)
            self.assertEqual(self.client.post(f'/variantes/{variant}/stock/reposiciones',json={'cantidad':1}).status_code,200)
            self.until(socket,'stock.changed')

    def test_real_uvicorn_websocket_transport(self):
        from websockets.sync.client import connect
        users,_,variant=self.prepare()
        with network_socket.socket() as reservation:
            reservation.bind(('127.0.0.1',0))
            port=reservation.getsockname()[1]
        child_env=os.environ.copy()
        child_env.update(WS_ENABLED='true',CACHE_ENABLED='false',
            CACHE_REDIS_URL=os.environ['CACHE_TEST_REDIS_URL'],
            PGOPTIONS='-c search_path='+self.schema)
        process=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app',
            '--host','127.0.0.1','--port',str(port),'--ws','websockets-sansio',
            '--no-access-log','--log-level','warning'],env=child_env,
            cwd=Path(__file__).resolve().parents[2],stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=monotonic()+12
            while True:
                self.assertIsNone(process.poll(),'El servidor de prueba no arrancó')
                try:
                    connection=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
                    connection.request('GET','/health')
                    response=connection.getresponse()
                    response.read()
                    connection.close()
                    if response.status==200:
                        break
                except OSError:
                    pass
                if monotonic()>deadline:
                    self.fail('Tiempo de arranque del servidor agotado')
                sleep(.05)
            with connect(f'ws://127.0.0.1:{port}/ws/events',origin=ORIGIN['origin'],
                         proxy=None,open_timeout=3,close_timeout=2) as websocket:
                websocket.send(json.dumps({'type':'authenticate',
                    'access_token':create_access_token(users[0][0],'usuario')}))
                self.assertEqual(json.loads(websocket.recv(timeout=3))['type'],'ready')
                connection=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
                connection.request('POST',f'/variantes/{variant}/stock/reposiciones',
                    body=json.dumps({'cantidad':1}),headers={'Content-Type':'application/json',
                    'Authorization':'Bearer '+create_access_token(users[2][0],'admin')})
                response=connection.getresponse()
                response.read()
                connection.close()
                self.assertEqual(response.status,200)
                deadline=monotonic()+4
                while True:
                    message=json.loads(websocket.recv(timeout=3))
                    if message['type']=='stock.changed':
                        self.assertEqual(message['variante_id'],variant)
                        break
                    if monotonic()>deadline:
                        self.fail('No llegó aviso por el transporte real')
            print('WEBSOCKET_NETWORK_SMOKE: Uvicorn + websockets-sansio + JWT + PostgreSQL + Redis OK')
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
