from unittest.mock import Mock

from pydantic import TypeAdapter
import pytest
from redis.exceptions import ConnectionError

from app.config.cache import CacheSettings
from app.schemas.producto import ProductoOut
from app.services.cache import create_cache
from app.services.catalog_cache import CatalogCache
from app.tests.test_cache import MemoryRedis

PRODUCT = {'id': 1, 'nombre': 'Zapatilla Sol', 'marca': None, 'descripcion': None,
           'precio': '25.00', 'activo': True}


def configured(enabled=True):
    store = MemoryRedis()
    config = CacheSettings(_env_file=None, CACHE_ENABLED=enabled, CACHE_TTL_SECONDS=2)
    manager = CatalogCache(create_cache(config, client=store))
    session = Mock()
    session.execute.return_value.one.return_value = ('test-incarnation', 1)
    loader = Mock(return_value=[PRODUCT])
    return manager, store, session, loader


def read(manager, session, loader, **query):
    return manager.read(session, 'productos', query, TypeAdapter(list[ProductoOut]), loader)


def test_hit_skips_catalog_query_but_checks_committed_revision():
    manager, store, session, loader = configured()
    assert read(manager, session, loader)[0].precio == read(manager, session, loader)[0].precio
    loader.assert_called_once()
    assert session.execute.call_count == 2
    assert len(store.values) == 1


def test_disabled_cache_never_queries_revision_or_redis():
    manager, store, session, loader = configured(enabled=False)
    read(manager, session, loader)
    read(manager, session, loader)
    session.execute.assert_not_called()
    assert loader.call_count == 2
    assert not store.values


def test_filters_pagination_and_order_do_not_collide():
    manager, _, session, loader = configured()
    read(manager, session, loader, skip=0, limit=1, activo=True)
    read(manager, session, loader, activo=True, limit=1, skip=0)
    assert loader.call_count == 1
    read(manager, session, loader, skip=1, limit=1, activo=True)
    read(manager, session, loader, skip=0, limit=1, activo=False)
    assert loader.call_count == 3


def test_expiration_returns_to_source():
    manager, store, session, loader = configured()
    read(manager, session, loader)
    store.now = 2
    read(manager, session, loader)
    assert loader.call_count == 2


def test_committed_revision_invalidates_without_successful_redis_delete():
    manager, store, session, loader = configured()
    read(manager, session, loader)
    store.delete = Mock(side_effect=ConnectionError('private-data-must-not-be-logged'))
    session.execute.return_value.one.return_value = ('test-incarnation', 2)
    loader.return_value = [{**PRODUCT, 'precio': '30.00'}]
    assert str(read(manager, session, loader)[0].precio) == '30.00'
    assert loader.call_count == 2
    assert len(store.values) == 2  # Old entry remains physically, but is unreachable.
    store.delete.assert_not_called()


def test_outage_and_recovery_cannot_resurrect_old_revision(capsys):
    manager, store, session, loader = configured()
    read(manager, session, loader)
    original_get, original_set = store.get, store.set
    store.get = Mock(side_effect=ConnectionError('private-url'))
    store.set = Mock(side_effect=ConnectionError('private-url'))
    session.execute.return_value.one.return_value = ('test-incarnation', 2)
    loader.return_value = [{**PRODUCT, 'precio': '30.00'}]
    assert str(read(manager, session, loader)[0].precio) == '30.00'
    store.get, store.set = original_get, original_set
    assert str(read(manager, session, loader)[0].precio) == '30.00'
    assert 'private-url' not in capsys.readouterr().err


def test_different_database_incarnation_cannot_share_payload():
    manager, _, session, loader = configured()
    read(manager, session, loader)
    session.execute.return_value.one.return_value = ('another-database', 1)
    read(manager, session, loader)
    assert loader.call_count == 2


def test_invalid_cached_schema_is_reloaded():
    manager, store, session, loader = configured()
    read(manager, session, loader)
    key = next(iter(store.values))
    store.set(key, '[{"wrong":"schema"}]', ex=2)
    assert read(manager, session, loader)[0].id == 1
    assert loader.call_count == 2


def test_source_error_is_not_cached_and_resources_close():
    manager, store, session, loader = configured()
    loader.side_effect = RuntimeError('source failure')
    with pytest.raises(RuntimeError):
        read(manager, session, loader)
    assert not store.values
    manager.close()
    assert store.closed


def test_disabled_startup_does_not_require_migration():
    import asyncio
    from fastapi import FastAPI
    from unittest.mock import patch
    from app.main import lifespan
    manager, store, _, _ = configured(enabled=False)
    application = FastAPI()
    async def run():
        async with lifespan(application):
            assert application.state.catalog_cache is not None
    with patch('app.main.create_cache', return_value=manager.cache), patch('app.main.SessionLocal') as factory:
        asyncio.run(run())
        factory.assert_not_called()
    assert application.state.catalog_cache is None


def test_enabled_startup_failure_closes_resources_without_creating_schema():
    import asyncio
    from fastapi import FastAPI
    from unittest.mock import patch
    from app.main import lifespan
    manager, store, _, _ = configured()
    application = FastAPI()
    session = Mock()
    session.execute.side_effect = RuntimeError('missing migration')
    async def run():
        async with lifespan(application):
            raise AssertionError('Startup must fail before serving requests')
    with patch('app.main.create_cache', return_value=manager.cache), patch('app.main.SessionLocal') as factory:
        factory.return_value.__enter__.return_value = session
        with pytest.raises(RuntimeError, match='missing migration'):
            asyncio.run(run())
    assert store.closed
    assert application.state.catalog_cache is None
