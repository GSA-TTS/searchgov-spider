import pytest

from search_gov_crawler.scheduling.redis import (
    get_redis_connection_args,
    get_redis_connection_args_for_settings,
    init_redis_client,
)


@pytest.fixture
def clear_redis_env_vars(monkeypatch):
    monkeypatch.delenv("REDIS_HOST", raising=False)
    monkeypatch.delenv("REDIS_PORT", raising=False)
    monkeypatch.delenv("REDIS_SSL", raising=False)


@pytest.fixture
def set_redis_env_vars(monkeypatch):
    monkeypatch.setenv("REDIS_HOST", "test-host")
    monkeypatch.setenv("REDIS_PORT", "1234")


@pytest.fixture
def set_redis_env_vars_ssl(monkeypatch):
    monkeypatch.setenv("REDIS_HOST", "test-host")
    monkeypatch.setenv("REDIS_PORT", "1234")
    monkeypatch.setenv("REDIS_SSL", "True")


@pytest.mark.usefixtures("clear_redis_env_vars")
def test_get_redis_connection_args_default():
    assert get_redis_connection_args() == {
        "host": "localhost",
        "port": 6379,
        "db": 1,
    }


@pytest.mark.usefixtures("set_redis_env_vars")
def test_get_redis_connection_args_custom():
    assert get_redis_connection_args() == {
        "host": "test-host",
        "port": 1234,
        "db": 1,
    }


@pytest.mark.usefixtures("set_redis_env_vars_ssl")
def test_get_redis_connection_args_custom_ssl():
    assert get_redis_connection_args() == {"host": "test-host", "port": 1234, "db": 1, "ssl": True}


@pytest.mark.usefixtures("clear_redis_env_vars")
def test_get_redis_connection_db_arg():
    assert get_redis_connection_args(db=100) == {
        "host": "localhost",
        "port": 6379,
        "db": 100,
    }


@pytest.mark.usefixtures("clear_redis_env_vars")
def test_get_redis_connection_args_for_settings():
    assert get_redis_connection_args_for_settings() == ("localhost", 6379, 1, {})


@pytest.mark.usefixtures("set_redis_env_vars_ssl")
def test_get_redis_connection_args_for_settings_ssl():
    assert get_redis_connection_args_for_settings() == ("test-host", 1234, 1, {"ssl": True})


@pytest.mark.usefixtures("set_redis_env_vars")
def test_init_redis_client(monkeypatch, mock_redis_client):
    def mock_redis(*_args, **_kwargs):
        return mock_redis_client

    monkeypatch.setattr("search_gov_crawler.scheduling.redis.Redis", mock_redis)
    assert init_redis_client().ping()


@pytest.mark.usefixtures("clear_redis_env_vars")
def test_init_redis_client_with_extra_args(caplog, monkeypatch, mock_redis_client):
    extra_args = {"db": 5, "new": "connection arg"}
    expected_connection_args = {"host": "localhost", "port": 6379, "db": 5, "new": "connection arg"}

    def mock_redis(*_args, **_kwargs):
        return mock_redis_client

    monkeypatch.setattr("search_gov_crawler.scheduling.redis.Redis", mock_redis)
    with caplog.at_level("DEBUG"):
        init_redis_client(**extra_args)

    assert f"Attempting conection to redis with args {expected_connection_args}" in caplog.messages


@pytest.mark.usefixtures("clear_redis_env_vars")
def test_get_redis_connection_args_ssl(monkeypatch):
    monkeypatch.setenv("REDIS_SSL", "true")
    assert get_redis_connection_args() == {
        "host": "localhost",
        "port": 6379,
        "db": 1,
        "ssl": True,
    }
