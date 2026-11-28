"""Tiny JSON file cache for slow free APIs (Nominatim, Overpass, Wikidata).

One file per key in CACHE_DIR (default: backend/cache). Delete the folder to reset.
"""
import json
import os
import re
import time
from pathlib import Path

DEFAULT_TTL_S = 7 * 24 * 3600  # OSM data for a city center barely changes in a week
# "Any age": used as a fallback when the live API is down
FOREVER_S = 10 ** 10


def _dir() -> Path:
    return Path(os.getenv("CACHE_DIR", "cache"))


def _path(key: str) -> Path:
    # Keys become file names: keep them safe on Windows
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", key.lower())
    return _dir() / f"{safe}.json"


def cache_get(key: str, ttl_s: int | None = DEFAULT_TTL_S):
    """Return cached JSON data, or None if missing, expired or unreadable.

    ttl_s=None ignores age: used as a fallback when the live API is down.
    """
    path = _path(key)
    try:
        if ttl_s is not None and time.time() - path.stat().st_mtime > ttl_s:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def cache_put(key: str, data) -> None:
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temp file first so a crash never leaves half a JSON behind
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
