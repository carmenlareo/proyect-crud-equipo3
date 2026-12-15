"""Configuración independiente: no abre conexiones ni activa rutas de caché."""
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CacheSettings(BaseSettings):
    CACHE_ENABLED: bool = False
    CACHE_REDIS_URL: SecretStr = SecretStr('redis://127.0.0.1:6379/0')
    CACHE_NAMESPACE: str = Field(default='equipo3:cache:v1', pattern=r'^[A-Za-z0-9][A-Za-z0-9:_-]{0,63}$')
    CACHE_TTL_SECONDS: int = Field(default=60, gt=0, le=86400)
    CACHE_CONNECT_TIMEOUT: float = Field(default=0.5, gt=0, le=5, allow_inf_nan=False)
    CACHE_SOCKET_TIMEOUT: float = Field(default=1.0, gt=0, le=5, allow_inf_nan=False)
    CACHE_MAX_CONNECTIONS: int = Field(default=5, gt=0, le=20)

    model_config = SettingsConfigDict(
        env_file='.env', env_file_encoding='utf-8', case_sensitive=True, extra='ignore',
        hide_input_in_errors=True,
    )

    @field_validator('CACHE_REDIS_URL')
    @classmethod
    def validar_url(cls, value: SecretStr) -> SecretStr:
        try:
            parsed = urlsplit(value.get_secret_value())
            valid = (parsed.scheme in ('redis', 'rediss') and parsed.hostname
                     and not parsed.query and not parsed.fragment
                     and (parsed.port is None or 0 < parsed.port <= 65535)
                     and (parsed.path in ('', '/') or parsed.path[1:].isdigit()))
        except ValueError:
            valid = False
        if not valid:
            raise ValueError('URL Redis inválida: usar redis:// o rediss:// con host y sin parámetros')
        return value
