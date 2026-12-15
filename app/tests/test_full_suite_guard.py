"""An accidental pytest invocation must not recreate a local test database."""
from unittest.mock import MagicMock, Mock
import pytest
from app.tests import conftest


@pytest.mark.parametrize('value',[None,'0'])
def test_full_fixture_requires_optin_before_touching_database(monkeypatch,value):
    if value is None:
        monkeypatch.delenv('RUN_FULL_POSTGRES_TESTS',raising=False)
    else:
        monkeypatch.setenv('RUN_FULL_POSTGRES_TESTS',value)
    drop=Mock()
    create=Mock()
    monkeypatch.setattr(conftest,'_drop_test_db_if_exists',drop)
    monkeypatch.setattr(conftest,'_ensure_test_db_exists',create)
    generator=conftest._setup_postgres_test_database.__wrapped__()
    with pytest.raises(RuntimeError,match='Suite completa no activada'):
        next(generator)
    drop.assert_not_called()
    create.assert_not_called()


def test_explicit_optin_keeps_one_setup_and_one_teardown(monkeypatch):
    monkeypatch.setenv('RUN_FULL_POSTGRES_TESTS','1')
    drop,create,init=Mock(),Mock(),Mock()
    engine=MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.return_value.scalar.return_value='zapateria_test'
    monkeypatch.setattr(conftest,'_drop_test_db_if_exists',drop)
    monkeypatch.setattr(conftest,'_ensure_test_db_exists',create)
    monkeypatch.setattr(conftest,'_init_schema',init)
    monkeypatch.setattr(conftest,'create_engine',lambda *args,**kwargs:engine)
    generator=conftest._setup_postgres_test_database.__wrapped__()
    next(generator)
    create.assert_called_once()
    init.assert_called_once()
    assert drop.call_count==1
    with pytest.raises(StopIteration):
        next(generator)
    assert drop.call_count==2
