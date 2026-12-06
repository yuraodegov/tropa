"""Cache for slow free APIs (Nominatim, Overpass, Wikidata, Geoapify).

Two backends, same interface:
- Redis, when REDIS_URL is set (docker-compose, Kubernetes): shared by all
  server instances and survives restarts of the app container;
- JSON files in CACHE_DIR otherwise (local dev, Render free plan).
If Redis is configured but down, the file cache takes over: a cache problem
must never break planning.
"""
import json
import logging
import os
import re
import time
from pathlib import Path

log = logging.getLogger("tropa")

DEFAULT_TTL_S = 7 * 24 * 3600  # OSM data for a city center barely changes in a week
# "Any age": used as a fallback when the live API is down
FOREVER_S = 10 ** 10
# Redis keeps entries this long even if nobody reads them, then frees memory
REDIS_EXPIRE_S = 90 * 24 * 3600
KEY_PREFIX = "tropa:"

# Module state on purpose: one client per process, shared by all requests
_redis_client = None  # pylint: disable=invalid-name
_redis_failed_at = 0.0  # pylint: disable=invalid-name
REDIS_RETRY_S = 30  # after an error, do not hammer a dead Redis on every request


def _redis():
    """Redis client, or None when not configured / recently failing."""
    global _redis_client  # pylint: disable=global-statement
    url = os.getenv("REDIS_URL")
    if not url or time.time() - _redis_failed_at < REDIS_RETRY_S:
        return None
    if _redis_client is None:
        import redis  # pylint: disable=import-outside-toplevel  # lazily: the file backend needs no extra package

        # Short timeouts: a slow cache is worse than no cache
        _redis_client = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)
    return _redis_client


def _redis_error(e: Exception) -> None:
    global _redis_failed_at  # pylint: disable=global-statement
    _redis_failed_at = time.time()
    log.warning("redis unavailable, using file cache: %s", type(e).__name__)


# --- File backend --------------------------------------------------------

def _dir() -> Path:
    return Path(os.getenv("CACHE_DIR", "cache"))


def _path(key: str) -> Path:
    # Keys become file names: keep them safe on Windows
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", key.lower())
    return _dir() / f"{safe}.json"


def _file_get(key: str, ttl_s: int | None):
    path = _path(key)
    try:
        if ttl_s is not None and time.time() - path.stat().st_mtime > ttl_s:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _file_put(key: str, data) -> None:
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temp file first so a crash never leaves half a JSON behind
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# --- Public interface ----------------------------------------------------

def cache_get(key: str, ttl_s: int | None = DEFAULT_TTL_S):
    """Return cached JSON data, or None if missing, expired or unreadable.

    ttl_s=None ignores age: used as a fallback when the live API is down.
    The age check is done here, not by Redis expiry, so an "expired" entry
    is still there for that stale fallback.
    """
    client = _redis()
    if client is not None:
        try:
            raw = client.get(KEY_PREFIX + key)
        except Exception as e:  # pylint: disable=broad-exception-caught  # never fail the request
            _redis_error(e)
        else:
            if raw is None:
                return None
            try:
                entry = json.loads(raw)
            except ValueError:
                return None
            if ttl_s is not None and time.time() - entry["t"] > ttl_s:
                return None
            return entry["d"]
    return _file_get(key, ttl_s)


def cache_put(key: str, data) -> None:
    client = _redis()
    if client is not None:
        try:
            entry = json.dumps({"t": time.time(), "d": data}, ensure_ascii=False)
            client.set(KEY_PREFIX + key, entry, ex=REDIS_EXPIRE_S)
            return
        except Exception as e:  # pylint: disable=broad-exception-caught
            _redis_error(e)
    _file_put(key, data)
