"""Pruebas de caché sin Redis ni PostgreSQL. Usar --noconftest."""
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from pydantic import ValidationError
from redis.exceptions import ConnectionError, TimeoutError

from app.config.cache import CacheSettings
from app.services.cache import CacheRead, create_cache


class MemoryRedis:
    """Doble con reloj controlado; no pretende sustituir las pruebas de Redis real."""
    def __init__(self):
        self.now=0
        self.values={}
        self.closed=False

    def get(self,key):
        if key not in self.values:
            return None
        value,expires=self.values[key]
        if self.now>=expires:
            del self.values[key]
            return None
        return value

    def set(self,key,value,*,ex):
        self.values[key]=(value,self.now+ex)
        return True

    def delete(self,key):
        existed=self.get(key) is not None
        self.values.pop(key,None)
        return int(existed)

    def ping(self):
        return True

    def close(self):
        self.closed=True


def configured(client=None,**changes):
    config=CacheSettings(_env_file=None,CACHE_ENABLED=True,**changes)
    return create_cache(config,client=client if client is not None else MemoryRedis())


def test_disabled_cache_never_creates_client_or_opens_connection():
    with patch('app.services.cache.Redis.from_url') as factory:
        cache=create_cache(CacheSettings(_env_file=None))
        key=cache.key('catalogo')
        assert cache.get_json(key)==CacheRead(False)
        assert cache.set_json(key,{'items':[]}) is False
        assert cache.delete(key) is False
        assert cache.ping() is False
        cache.close()
        factory.assert_not_called()


def test_keys_are_stable_separate_filters_and_hide_literal_values():
    cache=configured()
    first=cache.key('catalogo',{'color':'negro','skip':0,'limit':10})
    assert first==cache.key('catalogo',{'limit':10,'skip':0,'color':'negro'})
    assert first!=cache.key('catalogo',{'color':'rojo','skip':0,'limit':10})
    assert first!=cache.key('catalogo',{'color':'negro','skip':10,'limit':10})
    assert first.startswith('equipo3:cache:v1:catalogo:')
    assert 'negro' not in first


@pytest.mark.parametrize('second_namespace',['equipo3:dos','equipo3:uno:hijo'])
def test_namespaces_cannot_delete_each_others_entries(second_namespace):
    client=MemoryRedis()
    first=configured(client,CACHE_NAMESPACE='equipo3:uno')
    second=configured(client,CACHE_NAMESPACE=second_namespace)
    key=first.key('catalogo')
    first.set_json(key,{'stock':5})
    with pytest.raises(ValueError):
        second.delete(key)
    assert second.get_json(second.key('catalogo'))==CacheRead(False)
    assert first.get_json(key).value=={'stock':5}


@pytest.mark.parametrize('value',[None,False,0,[],{},'áéíóú',{'precio':'49.90','items':[1,2]}])
def test_json_round_trip_distinguishes_null_from_miss(value):
    cache=configured()
    key=cache.key('catalogo')
    assert cache.get_json(key)==CacheRead(False)
    assert cache.set_json(key,value) is True
    result=cache.get_json(key)
    assert result.hit is True
    assert result.value==value


def test_expiration_uses_default_ttl_and_overrides_without_sleeping():
    client=MemoryRedis()
    cache=configured(client,CACHE_TTL_SECONDS=60)
    default=cache.key('catalogo',{'page':1})
    short=cache.key('catalogo',{'page':2})
    cache.set_json(default,[],ttl=None)
    cache.set_json(short,[],ttl=2)
    client.now=2
    assert cache.get_json(short).hit is False
    assert cache.get_json(default).hit is True
    client.now=60
    assert cache.get_json(default).hit is False


def test_delete_removes_only_the_selected_key():
    cache=configured()
    one=cache.key('catalogo',{'skip':0})
    two=cache.key('catalogo',{'skip':10})
    cache.set_json(one,1)
    cache.set_json(two,2)
    assert cache.delete(one) is True
    assert cache.delete(one) is False
    assert cache.get_json(one).hit is False
    assert cache.get_json(two).value==2


@pytest.mark.parametrize('ttl',[0,-1,True,'2',2.0,86401])
def test_bad_ttl_never_writes(ttl):
    client=Mock()
    cache=configured(client)
    with pytest.raises(ValueError):
        cache.set_json(cache.key('catalogo'),{},ttl=ttl)
    client.set.assert_not_called()


@pytest.mark.parametrize('payload',[float('nan'),float('inf'),Decimal('1.50'),{1:'ambigua'}])
def test_unsupported_json_never_writes(payload):
    client=Mock()
    cache=configured(client)
    with pytest.raises((TypeError,ValueError)):
        cache.set_json(cache.key('catalogo'),payload)
    client.set.assert_not_called()


@pytest.mark.parametrize('raw',['{rota','NaN','Infinity','1e999',b'\xff'])
def test_corrupt_content_is_a_miss(raw):
    client=Mock()
    client.get.return_value=raw
    cache=configured(client)
    assert cache.get_json(cache.key('catalogo')).hit is False


@pytest.mark.parametrize('error',[ConnectionError,TimeoutError])
def test_outage_and_recovery_keep_working_without_logging_private_data(error):
    client=Mock()
    private='redis://persona:password-ficticio@host/0'
    client.get.side_effect=[error(private),'null']
    client.set.side_effect=[error(private),True]
    client.delete.side_effect=[error(private),1]
    client.ping.side_effect=[error(private),True]
    cache=configured(client)
    key=cache.key('catalogo',{'private-filter':'dato-ficticio'})
    with patch('app.services.cache.logger.warning') as log:
        assert cache.get_json(key).hit is False
        assert cache.get_json(key)==CacheRead(True,None)
        assert cache.set_json(key,{'dato':'privado'}) is False
        assert cache.set_json(key,{'dato':'privado'}) is True
        assert cache.delete(key) is False
        assert cache.delete(key) is True
        assert cache.ping() is False
        assert cache.ping() is True
    assert log.call_count==4
    messages=str(log.call_args_list)
    for forbidden in ('password-ficticio','dato-ficticio',key,'redis://'):
        assert forbidden not in messages


def test_close_releases_client_and_is_repeatable():
    client=MemoryRedis()
    cache=configured(client)
    cache.close()
    cache.close()
    assert client.closed is True
    assert cache.ping() is False


def test_client_creation_sets_bounded_timeouts_without_ping():
    with patch('app.services.cache.Redis.from_url') as factory:
        config=CacheSettings(_env_file=None,CACHE_ENABLED=True)
        create_cache(config)
    kwargs=factory.call_args.kwargs
    assert kwargs['socket_connect_timeout']==0.5
    assert kwargs['socket_timeout']==1.0
    assert kwargs['max_connections']==5
    assert kwargs['retry'].get_retries()==0
    factory.return_value.ping.assert_not_called()


@pytest.mark.parametrize('changes',[
    {'CACHE_TTL_SECONDS':0},{'CACHE_CONNECT_TIMEOUT':0},{'CACHE_SOCKET_TIMEOUT':float('inf')},
    {'CACHE_MAX_CONNECTIONS':0},{'CACHE_NAMESPACE':'*'},
    {'CACHE_REDIS_URL':'https://example.com'},{'CACHE_REDIS_URL':'redis://localhost:0/0'},
    {'CACHE_REDIS_URL':'redis://localhost/0?socket_timeout=0'},
])
def test_invalid_settings_are_rejected(changes):
    with pytest.raises(ValidationError):
        CacheSettings(_env_file=None,**changes)


def test_settings_hide_url_in_repr_and_invalid_input_errors():
    config=CacheSettings(_env_file=None,CACHE_REDIS_URL='redis://user:secreto-ficticio@localhost/0')
    assert 'secreto-ficticio' not in repr(config)
    with pytest.raises(ValidationError) as caught:
        CacheSettings(_env_file=None,CACHE_REDIS_URL='https://user:secreto-ficticio@localhost')
    assert 'secreto-ficticio' not in str(caught.value)


def test_environment_values_work_without_changing_shared_settings(monkeypatch):
    monkeypatch.setenv('CACHE_ENABLED','true')
    monkeypatch.setenv('CACHE_TTL_SECONDS','25')
    config=CacheSettings(_env_file=None)
    assert config.CACHE_ENABLED is True
    assert config.CACHE_TTL_SECONDS==25
