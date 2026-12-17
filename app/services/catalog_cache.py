"""Caché del catálogo público; revisión transaccional en PostgreSQL."""
from collections.abc import Callable
from typing import Any

from fastapi import Request
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.cache import JsonCache
from app.utils.logger import get_logger

logger = get_logger(__name__)
REVISION_SQL = text('SELECT incarnation::text, revision FROM cache_catalogo_revision WHERE id=1')


class CatalogCache:
    def __init__(self, cache: JsonCache):
        self.cache = cache

    def read(self, db: Session, resource: str, parameters: dict[str, Any],
             adapter: TypeAdapter, loader: Callable[[], Any]) -> Any:
        if not self.cache.enabled:
            return loader()
        # A committed database revision is authoritative even after Redis outages.
        # An incarnation separates databases/schemas sharing the same Redis server.
        incarnation, revision = db.execute(REVISION_SQL).one()
        key = self.cache.key(resource, {
            'scope': 'public-catalog-v1', 'incarnation': incarnation,
            'revision': revision, 'query': parameters,
        })
        cached = self.cache.get_json(key)
        if cached.hit:
            try:
                return adapter.validate_python(cached.value)
            except ValidationError:
                logger.warning('Respuesta de catálogo en caché inválida; consultar PostgreSQL')
                self.cache.delete(key)
        result = adapter.validate_python(loader(), from_attributes=True)
        self.cache.set_json(key, adapter.dump_python(result, mode='json'))
        return result

    def close(self) -> None:
        self.cache.close()


def get_catalog_cache(request: Request) -> CatalogCache | None:
    # Test clients that do not start lifespan simply bypass caching.
    return getattr(request.app.state, 'catalog_cache', None)


def read_catalog(catalog: CatalogCache | None, db: Session, resource: str,
                 parameters: dict[str, Any], adapter: TypeAdapter,
                 loader: Callable[[], Any]) -> Any:
    if catalog is None:
        return loader()
    return catalog.read(db, resource, parameters, adapter, loader)
