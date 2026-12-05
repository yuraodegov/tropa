"""Redis cache backend and its fallback to files."""
import time

import pytest

import app.cache as cache


class FakeRedis:
    """Just enough of redis.Redis for the cache: get/set in a dict."""

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key] = value.encode()


class DeadRedis:
    def get(self, key):
        raise ConnectionError("redis down")

    def set(self, key, value, ex=None):
        raise ConnectionError("redis down")


@pytest.fixture
def use(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("REDIS_URL", "redis://fake:6379/0")
    monkeypatch.setattr(cache, "_redis_failed_at", 0.0)

    def install(client):
        monkeypatch.setattr(cache, "_redis_client", client)
        return client
    return install


def test_roundtrip_and_ttl_in_redis(use, tmp_path):
    fake = use(FakeRedis())
    cache.cache_put("geo_v2_rome", [41.89, 12.48])
    assert "tropa:geo_v2_rome" in fake.data
    assert not list(tmp_path.iterdir())                  # nothing written to files
    assert cache.cache_get("geo_v2_rome") == [41.89, 12.48]
    assert cache.cache_get("geo_v2_rome", ttl_s=-1) is None          # expired
    assert cache.cache_get("geo_v2_rome", ttl_s=None) == [41.89, 12.48]  # stale fallback


def test_dead_redis_falls_back_to_files(use, tmp_path):
    use(DeadRedis())
    cache.cache_put("k", {"a": 1})            # redis fails -> file written
    assert list(tmp_path.glob("*.json"))
    assert cache._redis_failed_at > 0          # and redis is paused for a while
    assert cache.cache_get("k") == {"a": 1}    # read from the file, no exception


def test_no_redis_url_uses_files(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("REDIS_URL", raising=False)
    cache.cache_put("k", [1])
    assert cache.cache_get("k") == [1]
