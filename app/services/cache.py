"""Caché JSON opcional. No sustituye PostgreSQL ni determina permisos."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from typing import Any, Protocol

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.config.cache import CacheSettings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class CacheClient(Protocol):
    def get(self, key: str) -> str | bytes | None: ...
    def set(self, key: str, value: str, *, ex: int) -> Any: ...
    def delete(self, key: str) -> int: ...
    def ping(self) -> bool: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class CacheRead:
    hit: bool
    value: Any = None


def _encode_json(value: Any) -> str:
    # Las claves de los objetos JSON son texto; evitar conversiones ambiguas.
    def validate_keys(item):
        if isinstance(item, dict):
            if any(not isinstance(key, str) for key in item):
                raise TypeError('Los objetos JSON deben tener claves de texto')
            for child in item.values():
                validate_keys(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                validate_keys(child)
    validate_keys(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


class JsonCache:
    def __init__(self, client: CacheClient | None, settings: CacheSettings):
        self._client = client
        self._namespace = settings.CACHE_NAMESPACE
        self._ttl = settings.CACHE_TTL_SECONDS

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def key(self, resource: str, parameters: dict[str, Any] | None = None) -> str:
        if not isinstance(resource, str) or re.fullmatch(r'[a-z][a-z0-9_-]{0,63}', resource) is None:
            raise ValueError('Recurso de caché inválido')
        if parameters is not None and not isinstance(parameters, dict):
            raise TypeError('Los parámetros de la clave deben ser un objeto JSON')
        digest = sha256(_encode_json(parameters if parameters is not None else {}).encode('utf-8')).hexdigest()
        return f'{self._namespace}:{resource}:{digest}'

    def _validate_key(self, key: str) -> None:
        pattern = re.escape(self._namespace) + r':[a-z][a-z0-9_-]{0,63}:[0-9a-f]{64}'
        if not isinstance(key, str) or re.fullmatch(pattern, key) is None:
            raise ValueError('La clave debe pertenecer al espacio de nombres configurado')

    def get_json(self, key: str) -> CacheRead:
        self._validate_key(key)
        if self._client is None:
            return CacheRead(False)
        try:
            raw = self._client.get(key)
            if raw is None:
                return CacheRead(False)
            value = json.loads(raw)
            _encode_json(value)  # Rechazar también NaN, Infinity y desbordamiento de float.
            return CacheRead(True, value)
        except RedisError:
            logger.warning('Caché no disponible durante lectura; usar la fuente de datos')
        except (ValueError, UnicodeError):
            logger.warning('Entrada de caché inválida; usar la fuente de datos')
        return CacheRead(False)

    def set_json(self, key: str, value: Any, *, ttl: int | None = None) -> bool:
        self._validate_key(key)
        expiration = self._ttl if ttl is None else ttl
        if type(expiration) is not int or not 1 <= expiration <= 86400:
            raise ValueError('TTL debe ser un entero entre 1 y 86400 segundos')
        payload = _encode_json(value)
        if self._client is None:
            return False
        try:
            # SET con EX aplica dato y caducidad en un solo comando.
            return bool(self._client.set(key, payload, ex=expiration))
        except RedisError:
            logger.warning('Caché no disponible durante escritura; continuar sin caché')
            return False

    def delete(self, key: str) -> bool:
        self._validate_key(key)
        if self._client is None:
            return False
        try:
            return bool(self._client.delete(key))
        except RedisError:
            logger.warning('Caché no disponible durante eliminación')
            return False

    def ping(self) -> bool:
        if self._client is None:
            return False
        try:
            return bool(self._client.ping())
        except RedisError:
            logger.warning('Caché no disponible durante comprobación de conexión')
            return False

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except RedisError:
                logger.warning('No se pudo cerrar el cliente de caché')
            finally:
                self._client = None


def create_cache(settings: CacheSettings | None = None, *, client: CacheClient | None = None) -> JsonCache:
    config = settings if settings is not None else CacheSettings()
    if not config.CACHE_ENABLED:
        return JsonCache(None, config)
    if client is None:
        client = Redis.from_url(
            config.CACHE_REDIS_URL.get_secret_value(), decode_responses=True,
            socket_connect_timeout=config.CACHE_CONNECT_TIMEOUT,
            socket_timeout=config.CACHE_SOCKET_TIMEOUT,
            max_connections=config.CACHE_MAX_CONNECTIONS,
            retry=Retry(NoBackoff(), 0), protocol=2,
        )
    return JsonCache(client, config)
