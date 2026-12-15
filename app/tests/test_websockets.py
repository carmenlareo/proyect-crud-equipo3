import asyncio
from time import monotonic, time
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
import pytest
from redis.exceptions import ConnectionError
from starlette.websockets import WebSocketDisconnect

from app.config.cache import CacheSettings
from app.config.events import EventSettings
from app.main import app
from app.api.ws import Principal, resolve_principal
from app.modelos.usuario import Usuario
from app.modelos.cliente import Cliente
from app.modelos.pedido import Pedido
from app.modelos.variante import Variante
from app.services.events import EventHub, EventNotice, PUBLISHER_KEY
from app.services.variante_service import cambiar_stock

ORIGIN = {'origin': 'http://localhost:8000'}
SCOPE = '12a438a8-fc36-4f37-85ca-3f2a9fa02e90'


@pytest.fixture
def socket_context():
    settings = EventSettings(_env_file=None, WS_ENABLED=True, WS_AUTH_TIMEOUT=.2,
                             WS_HEARTBEAT_SECONDS=.1, WS_QUEUE_SIZE=2)
    hub = EventHub(settings, CacheSettings(_env_file=None), SCOPE,
                   publisher=Mock(), subscriber=AsyncMock())
    with TestClient(app) as client, patch('app.api.ws.resolve_principal') as resolver:
        resolver.return_value = (Principal(1, 'usuario', time()+60), None)
        old = app.state.events
        app.state.events = hub
        try:
            yield client, hub, resolver
        finally:
            client.portal.call(hub.close)
            app.state.events = old


def authenticate(socket):
    socket.send_json({'type':'authenticate', 'access_token':'fictitious-token'})
    ready = socket.receive_json()
    assert ready['type'] == 'ready'
    assert ready['resync_required'] is True


@pytest.mark.parametrize('url,headers', [('/ws/events', {}),
    ('/ws/events', {'origin':'https://untrusted.example'}),
    ('/ws/events?access_token=fictitious', ORIGIN)])
def test_origin_and_query_rejected_before_authentication(socket_context, url, headers):
    client, _, resolver = socket_context
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect(url, headers=headers):
            pass
    assert error.value.code == 1008
    resolver.assert_not_called()


def test_disabled_endpoint_rejects_connections():
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect('/ws/events', headers=ORIGIN):
                pass


@pytest.mark.parametrize('message', ['not-json', '{}',
    '{"type":"authenticate","access_token":"x","role":"admin"}', 'x'*5000])
def test_invalid_auth_frame_is_rejected_without_echo(socket_context, message):
    client, _, resolver = socket_context
    with client.websocket_connect('/ws/events', headers=ORIGIN) as socket:
        socket.send_text(message)
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008
        assert message not in error.value.reason
    resolver.assert_not_called()


def test_authentication_timeout_cleans_connection(socket_context):
    client, hub, _ = socket_context
    with client.websocket_connect('/ws/events', headers=ORIGIN) as socket:
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008
    assert not hub._subscriptions


def test_invalid_account_is_rejected(socket_context):
    client, hub, resolver = socket_context
    resolver.return_value = (None, None)
    with client.websocket_connect('/ws/events', headers=ORIGIN) as socket:
        socket.send_json({'type':'authenticate','access_token':'fictitious-token'})
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()
    assert not hub._subscriptions


def test_two_clients_receive_event_and_disconnect_cleanup(socket_context):
    client, hub, resolver = socket_context
    def resolve(token, notice=None):
        return Principal(1,'usuario',time()+60), (
            {'type':notice.type,'variante_id':notice.id} if notice else None)
    resolver.side_effect = resolve
    async def wait_count(expected):
        async def wait():
            while len(hub._subscriptions) != expected:
                await asyncio.sleep(.01)
        await asyncio.wait_for(wait(),1)
    for attempt in range(10):
        with client.websocket_connect('/ws/events',headers=ORIGIN) as first:
            authenticate(first)
            with client.websocket_connect('/ws/events',headers=ORIGIN) as second:
                authenticate(second)
                assert len(hub._subscriptions) == 2
                client.portal.call(hub._offer, EventNotice(type='stock.changed',id=7))
                for socket in (first,second):
                    for _ in range(10):
                        message = socket.receive_json()
                        if message['type'] == 'stock.changed':
                            assert message == {'type':'stock.changed','variante_id':7}
                            break
                    else:
                        pytest.fail('No llegó aviso al cliente')
            client.portal.call(wait_count,1)
        client.portal.call(wait_count,0)


def test_heartbeat_requests_resync_and_revoked_account_closes(socket_context):
    client, hub, resolver = socket_context
    with client.websocket_connect('/ws/events',headers=ORIGIN) as socket:
        authenticate(socket)
        assert socket.receive_json()['resync_required'] is True
        resolver.return_value = (None,None)
        client.portal.call(hub._offer, None)
        for _ in range(3):
            try:
                socket.receive_json()
            except WebSocketDisconnect as error:
                assert error.code == 1008
                break
        else:
            pytest.fail('La cuenta revocada no se desconectó')


def test_client_cannot_send_write_commands(socket_context):
    client, _, _ = socket_context
    with client.websocket_connect('/ws/events',headers=ORIGIN) as socket:
        authenticate(socket)
        socket.send_json({'type':'set_stock','stock':99})
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008


def test_frequent_ping_does_not_suppress_periodic_resync(socket_context):
    client, _, _ = socket_context
    with client.websocket_connect('/ws/events',headers=ORIGIN) as socket:
        authenticate(socket)
        found = False
        deadline = monotonic()+1
        while monotonic()<deadline:
            socket.send_json({'type':'ping'})
            message = socket.receive_json()
            if message['type'] == 'heartbeat':
                assert message['resync_required']
                found = True
                break
        assert found


@pytest.mark.parametrize('origin', ['*','https://*.example.com','https://user:password@example.com','https://example.com/path'])
def test_settings_reject_non_exact_origins(origin):
    with pytest.raises(ValidationError):
        EventSettings(_env_file=None, WS_ALLOWED_ORIGINS=[origin])


def test_connection_and_queue_limits():
    hub = EventHub(EventSettings(_env_file=None,WS_ENABLED=True,WS_MAX_CONNECTIONS=1,WS_QUEUE_SIZE=1),
        CacheSettings(_env_file=None),SCOPE,publisher=Mock(),subscriber=AsyncMock())
    async def run():
        sub = hub.subscribe()
        with pytest.raises(RuntimeError):
            hub.subscribe()
        hub._offer(EventNotice(type='stock.changed',id=1))
        hub._offer(EventNotice(type='stock.changed',id=2))
        assert sub.overflow
        assert sub.queue.qsize() == 1
        await hub.close()
        assert not hub._subscriptions
    asyncio.run(run())


@pytest.mark.parametrize('role,active,owner,allowed', [
    ('usuario',True,1,True), ('usuario',True,2,False),
    ('admin',True,2,True), ('admin',False,1,False), ('empleado',True,1,False)])
def test_delivery_uses_database_role_activity_and_owner(role,active,owner,allowed):
    session = Mock()
    objects = {
        Usuario: Usuario(id=1,nombre='Ficticio',email='ficticio@example.com',rol=role,activo=active,password_hash='unused'),
        Pedido: Pedido(id=7,cliente_id=3,estado='pendiente'),
        Cliente: Cliente(id=3,nombre='Ficticio',email='cliente@example.com',usuario_id=owner),
    }
    session.get.side_effect = lambda cls, identity: objects.get(cls)
    with patch('app.api.ws.decode_access_token', return_value={'sub':'1','exp':time()+60,'rol':'admin'}), \
         patch('app.api.ws.database.SessionLocal') as factory:
        factory.return_value.__enter__.return_value = session
        _, message = resolve_principal(SecretStr('fake'),EventNotice(type='pedido.changed',id=7))
    assert bool(message) == allowed


@pytest.mark.parametrize('payload', [None, {}, {'sub':True,'exp':9999999999},
    {'sub':'-1','exp':9999999999}, {'sub':'1'}, {'sub':'1','exp':0},
    {'sub':'1','exp':float('inf')}, {'sub':'1','exp':True}])
def test_invalid_principal_does_not_open_database(payload):
    with patch('app.api.ws.decode_access_token',return_value=payload),patch('app.api.ws.database.SessionLocal') as factory:
        assert resolve_principal(SecretStr('fake')) == (None,None)
        factory.assert_not_called()


@pytest.mark.parametrize('failure',[None,'flush','commit','publisher'])
def test_stock_publication_occurs_after_commit_and_failure_does_not_undo_order(failure):
    actions=[]
    publisher=Mock()
    publisher.publish.side_effect = lambda notice: actions.append('publish')
    if failure == 'publisher':
        publisher.publish.side_effect = ConnectionError('private-url')
    db=Mock()
    db.info={PUBLISHER_KEY:publisher}
    db.scalar.return_value=Variante(id=1,producto_id=1,sku='SOL-38-NEG',talla='38',color='negro',stock=3,activo=True)
    db.commit.side_effect=lambda: actions.append('commit')
    if failure in ('flush','commit'):
        getattr(db,failure).side_effect=RuntimeError('test failure')
        with pytest.raises(RuntimeError):
            cambiar_stock(db,1,1)
        publisher.publish.assert_not_called()
    else:
        assert cambiar_stock(db,1,1).stock == 4
        assert actions[0] == 'commit'
        if failure is None:
            assert actions == ['commit','publish']
        db.rollback.assert_not_called()
