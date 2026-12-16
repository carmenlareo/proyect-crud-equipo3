"""Difusión compartida y avisos mínimos; los datos se recuperan por REST."""
import asyncio
from contextlib import suppress
from dataclasses import dataclass
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from redis import Redis
from redis import asyncio as async_redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from redis.asyncio.retry import Retry as AsyncRetry

from app.config.cache import CacheSettings
from app.config.events import EventSettings
from app.utils.logger import get_logger

logger = get_logger(__name__)
PUBLISHER_KEY = 'equipo3_event_publisher'


class EventNotice(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True)
    type: Literal['stock.changed', 'pedido.changed']
    id: int = Field(strict=True, gt=0, le=9223372036854775807)


@dataclass(eq=False)
class Subscription:
    queue: asyncio.Queue
    overflow: bool = False


class EventHub:
    def __init__(self, settings: EventSettings, cache_settings: CacheSettings,
                 incarnation: str, *, publisher=None, subscriber=None):
        self.settings = settings
        self.enabled = settings.WS_ENABLED
        self.available = False
        self.channel = f'{settings.WS_NAMESPACE}:{UUID(incarnation)}'
        self.client_name = 'equipo3-events-'+uuid4().hex
        self._subscriptions: set[Subscription] = set()
        self._task = None
        self._closed = False
        self._publisher = publisher
        self._subscriber = subscriber
        if self.enabled:
            options = dict(decode_responses=True, socket_connect_timeout=cache_settings.CACHE_CONNECT_TIMEOUT,
                socket_timeout=cache_settings.CACHE_SOCKET_TIMEOUT, max_connections=cache_settings.CACHE_MAX_CONNECTIONS,
                retry=Retry(NoBackoff(), 0), protocol=2)
            url = cache_settings.CACHE_REDIS_URL.get_secret_value()
            if self._publisher is None:
                self._publisher = Redis.from_url(url, **options)
            if self._subscriber is None:
                # The listener has its own pool; PUBLISH never uses a subscribed connection.
                self._subscriber = async_redis.Redis.from_url(url, client_name=self.client_name,
                    **{**options, 'retry': AsyncRetry(NoBackoff(), 0)})

    async def start(self):
        if self.enabled and not self._closed and self._task is None:
            self._task = asyncio.create_task(self._listen(), name='equipo3-event-listener')

    def subscribe(self) -> Subscription:
        if self._closed or len(self._subscriptions) >= self.settings.WS_MAX_CONNECTIONS:
            raise RuntimeError('Capacidad de conexiones alcanzada')
        subscription = Subscription(asyncio.Queue(maxsize=self.settings.WS_QUEUE_SIZE))
        self._subscriptions.add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription):
        self._subscriptions.discard(subscription)

    def _offer(self, message):
        for subscription in tuple(self._subscriptions):
            try:
                subscription.queue.put_nowait(message)
            except asyncio.QueueFull:
                subscription.overflow = True

    def publish(self, notice: EventNotice) -> bool:
        if not self.enabled or self._closed:
            return False
        try:
            self._publisher.publish(self.channel, notice.model_dump_json())
            return True
        except RedisError:
            logger.warning('No se pudo publicar el aviso; conservar operación y recuperar por API')
            return False

    async def _listen(self):
        while not self._closed:
            try:
                async with self._subscriber.pubsub() as channel:
                    await channel.subscribe(self.channel)
                    deadline = monotonic()+5
                    while True:
                        acknowledgement = await channel.get_message(ignore_subscribe_messages=False, timeout=1)
                        if acknowledgement and acknowledgement.get('type') == 'subscribe':
                            break
                        if monotonic() >= deadline:
                            raise asyncio.TimeoutError
                    self.available = True
                    self._offer(None)  # Reconnected subscribers must refresh through REST.
                    while not self._closed:
                        message = await channel.get_message(ignore_subscribe_messages=True, timeout=1)
                        if message is None or message.get('type') != 'message':
                            await asyncio.sleep(0)
                            continue
                        raw = message.get('data')
                        if not isinstance(raw, (str, bytes)) or len(raw) > 1024:
                            logger.warning('Aviso no válido descartado')
                            continue
                        try:
                            notice = EventNotice.model_validate_json(raw)
                        except ValidationError:
                            logger.warning('Aviso no válido descartado')
                            continue
                        self._offer(notice)
            except (RedisError, asyncio.TimeoutError):
                self.available = False
                self._offer(None)
                logger.warning('Canal de avisos no disponible; recuperar estado por API')
                await asyncio.sleep(1)
            finally:
                self.available = False

    async def close(self):
        self._closed = True
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError, RedisError):
                await self._task
        for subscription in self._subscriptions:
            subscription.overflow = True
        self._subscriptions.clear()
        try:
            if self._subscriber is not None:
                await self._subscriber.aclose()
        except RedisError:
            logger.warning('No se pudo cerrar el suscriptor de avisos')
        finally:
            if self._publisher is not None:
                try:
                    self._publisher.close()
                except RedisError:
                    logger.warning('No se pudo cerrar el publicador de avisos')


def publish_committed(db, notices: list[EventNotice]):
    """Called explicitly after successful commits of API-owned transactions."""
    info = getattr(db, 'info', None)
    publisher = info.get(PUBLISHER_KEY) if isinstance(info, dict) else None
    if publisher is not None:
        for notice in notices:
            try:
                publisher.publish(notice)
            except RedisError:
                logger.warning('No se pudo publicar el aviso; conservar operación y recuperar por API')
