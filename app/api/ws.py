from anyio import CancelScope
"""Canal de avisos autenticado; no recibe órdenes de escritura."""
import asyncio
import json
from dataclasses import dataclass
from math import isfinite
from time import monotonic, time
from typing import Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.config import config as database
from app.modelos.usuario import Usuario
from app.modelos.cliente import Cliente
from app.modelos.pedido import Pedido
from app.services.auth_service import decode_access_token
from app.services.events import EventNotice
from app.utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)


class Authenticate(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)
    type: Literal['authenticate']
    access_token: SecretStr


@dataclass(frozen=True)
class Principal:
    id: int
    role: str
    expires: float


def resolve_principal(token: SecretStr, notice: EventNotice | None = None):
    payload = decode_access_token(token.get_secret_value())
    if not payload:
        return None, None
    subject, expires = payload.get('sub'), payload.get('exp')
    if (not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal()
            or not 0 < int(subject) <= 9223372036854775807
            or isinstance(expires, bool) or not isinstance(expires, (int, float))
            or not isfinite(expires) or expires <= time()):
        return None, None
    with database.SessionLocal() as db:
        user = db.get(Usuario, int(subject))
        if user is None or not user.activo or user.rol not in ('admin', 'usuario'):
            return None, None
        principal = Principal(user.id, user.rol, expires)
        if notice is None:
            return principal, None
        if notice.type == 'stock.changed':
            return principal, {'type': notice.type, 'variante_id': notice.id}
        order = db.get(Pedido, notice.id)
        if order is None:
            return principal, None
        customer = db.get(Cliente, order.cliente_id)
        if user.rol == 'admin' or (customer is not None and customer.usuario_id == user.id):
            return principal, {'type': notice.type, 'pedido_id': notice.id}
        return principal, None


@router.websocket('/ws/events')
async def events_socket(websocket: WebSocket):
    hub = getattr(websocket.app.state, 'events', None)
    if (hub is None or not hub.enabled or websocket.scope.get('query_string')
            or websocket.headers.get('origin') not in hub.settings.WS_ALLOWED_ORIGINS):
        await websocket.close(code=1008, reason='Canal no permitido')
        return
    await websocket.accept()
    subscription = None
    receiver = None
    queued = None
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), hub.settings.WS_AUTH_TIMEOUT)
        if len(raw.encode('utf-8')) > 4096:
            await websocket.close(code=1008, reason='Autenticación no válida')
            return
        auth = Authenticate.model_validate_json(raw)
        principal, _ = await run_in_threadpool(resolve_principal, auth.access_token)
        if principal is None:
            await websocket.close(code=1008, reason='Autenticación no válida')
            return
        try:
            subscription = hub.subscribe()
        except RuntimeError:
            await websocket.close(code=1013, reason='Canal ocupado; reintentar y consultar API')
            return
        await websocket.send_json({'type':'ready', 'protocol':1, 'resync_required':True,
                                   'notifications_available':hub.available})
        receiver = asyncio.create_task(websocket.receive())
        next_resync = monotonic()+hub.settings.WS_HEARTBEAT_SECONDS
        while True:
            principal, _ = await run_in_threadpool(resolve_principal, auth.access_token)
            if principal is None:
                await websocket.close(code=1008, reason='Sesión no válida')
                break
            if subscription.overflow:
                await websocket.close(code=1013, reason='Consultar API y reconectar')
                break
            queued = asyncio.create_task(subscription.queue.get())
            timeout = max(0.01, min(next_resync-monotonic(), principal.expires-time()))
            done, _ = await asyncio.wait({receiver, queued}, timeout=timeout,
                                         return_when=asyncio.FIRST_COMPLETED)
            if receiver in done:
                message = receiver.result()
                if message['type'] == 'websocket.disconnect':
                    break
                if len(message.get('text','').encode('utf-8')) > 128 or json.loads(message.get('text','')) != {'type':'ping'}:
                    await websocket.close(code=1008, reason='Mensaje no permitido')
                    break
                await websocket.send_json({'type':'pong'})
                receiver = asyncio.create_task(websocket.receive())
            if queued in done:
                notice = queued.result()
                if notice is None:
                    await websocket.send_json({'type':'resync', 'resync_required':True,
                                                'notifications_available':hub.available})
                else:
                    principal, event = await run_in_threadpool(resolve_principal, auth.access_token, notice)
                    if principal is None:
                        await websocket.close(code=1008, reason='Sesión no válida')
                        break
                    if event is not None:
                        await websocket.send_json(event)
            else:
                queued.cancel()
                # Preserve the enclosing ASGI cancellation while draining the
                # cancelled queue task; do not leak an unrelated cancellation.
                with CancelScope(shield=True):
                    await asyncio.gather(queued, return_exceptions=True)
            queued = None
            if monotonic() >= next_resync:
                await websocket.send_json({'type':'heartbeat', 'resync_required':True,
                                            'notifications_available':hub.available})
                next_resync = monotonic()+hub.settings.WS_HEARTBEAT_SECONDS
    except WebSocketDisconnect:
        pass
    except (ValidationError, json.JSONDecodeError, KeyError, asyncio.TimeoutError):
        await websocket.close(code=1008, reason='Mensaje no válido')
    except SQLAlchemyError:
        logger.warning('No se pudo validar la sesión del canal de avisos')
        await websocket.close(code=1011, reason='Canal no disponible; consultar API')
    finally:
        # Release membership before awaiting task cancellation: shutdown can
        # cancel this handler again while its asynchronous cleanup is running.
        if subscription is not None:
            hub.unsubscribe(subscription)
        for task in (receiver, queued):
            if task is not None and not task.done():
                task.cancel()
        with CancelScope(shield=True):
            await asyncio.gather(*(task for task in (receiver, queued) if task is not None), return_exceptions=True)
