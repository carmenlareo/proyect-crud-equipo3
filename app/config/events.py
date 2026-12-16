"""Configuración de avisos; no activa conexiones al importar."""
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class EventSettings(BaseSettings):
    WS_ENABLED: bool = False
    WS_ALLOWED_ORIGINS: list[str] = ['http://localhost:8000', 'http://127.0.0.1:8000']
    WS_NAMESPACE: str = Field(default='equipo3:events:v1', pattern=r'^[A-Za-z0-9][A-Za-z0-9:_-]{0,63}$')
    WS_AUTH_TIMEOUT: float = Field(default=5, gt=0, le=30, allow_inf_nan=False)
    WS_HEARTBEAT_SECONDS: float = Field(default=15, ge=0.1, le=60, allow_inf_nan=False)
    WS_MAX_CONNECTIONS: int = Field(default=100, ge=1, le=1000)
    WS_QUEUE_SIZE: int = Field(default=64, ge=1, le=1024)

    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8',
        case_sensitive=True, extra='ignore', hide_input_in_errors=True)

    @field_validator('WS_ALLOWED_ORIGINS')
    @classmethod
    def exact_origins(cls, values):
        normalized = []
        for value in values:
            try:
                parsed = urlsplit(value)
                valid = (parsed.scheme in ('http', 'https') and parsed.hostname
                    and not parsed.username and not parsed.password and parsed.path in ('', '/')
                    and not parsed.query and not parsed.fragment and '*' not in value
                    and (parsed.port is None or 0 < parsed.port <= 65535))
            except ValueError:
                valid = False
            if not valid:
                raise ValueError('Usar orígenes HTTP/HTTPS exactos, sin comodines ni rutas')
            normalized.append(value.rstrip('/'))
        if not normalized:
            raise ValueError('Se requiere al menos un origen permitido')
        return normalized
