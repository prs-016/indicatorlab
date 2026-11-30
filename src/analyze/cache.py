"""JSON cache for the any-stock search: S3 (bucket indicatorlab-data) on AWS, local disk on a laptop.

Keys are the contract's, e.g. analyze/resolve/us/NVDA.json or analyze/part2/us/NVDA/2026-11-16.json.
Each object is stored as {"saved_at": ISO time, "obj": ...}, so freshness is read from the object
itself and works the same on S3 and on disk. Objects written before the shared field name (`cached_at`)
still read. Joshua's src/reddit/on_demand.py uses the same functions with ages in seconds.

Root: INDICATORLAB_CACHE=local -> the repo's data/ folder (tests and laptops need no AWS); otherwise
INDICATORLAB_DATA if it is set, else s3://$INDICATORLAB_BUCKET (default indicatorlab-data).
"""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from src import storage
from src.config import ROOT

DEFAULT_BUCKET = "indicatorlab-data"
CACHE_ENV = "INDICATORLAB_CACHE"     # "local": keep everything under LOCAL_ROOT (tests, laptops)
LOCAL_ROOT = ROOT / "data"
# Freshness per key family (final-week contracts, "Cache"). FOREVER: past spike weeks never change.
FOREVER = None
RESOLVE_AGE = timedelta(days=30)
REDDIT_COUNTS_AGE = timedelta(hours=6)
WIKI_VIEWS_AGE = timedelta(hours=24)
CURRENT_WEEK_AGE = timedelta(hours=6)
RESULT_AGE = timedelta(hours=6)


def root() -> str:
    """Where cached objects live (see the module docstring)."""
    if os.getenv(CACHE_ENV, "").lower() == "local":
        return str(LOCAL_ROOT)
    data = os.getenv("INDICATORLAB_DATA", "")
    if data:
        return data.rstrip("/")
    return f"s3://{os.getenv('INDICATORLAB_BUCKET') or DEFAULT_BUCKET}"


def _uri(key: str) -> str:
    """Where `key` is stored. On S3 the key is percent-encoded: Arrow can't parse a URI holding a Hindi or
    Chinese title (or "?", "#"), and decodes the escapes back, so the object keeps its readable key."""
    base, key = root(), key.lstrip("/")
    return f"{base}/{quote(key, safe='/')}" if "://" in base else f"{base}/{key}"


def cache_get(key: str, max_age: timedelta | float | None, now: datetime | None = None):
    """The cached object under `key`, or None if missing or older than `max_age`.

    `max_age` is a timedelta or a number of seconds; None means never stale (past spike weeks).
    """
    hit = storage.read_json(_uri(key))
    if not isinstance(hit, dict) or "obj" not in hit:
        return None
    if max_age is not None:
        stamp = hit.get("saved_at") or hit.get("cached_at")
        if not stamp:
            return None
        if not isinstance(max_age, timedelta):
            max_age = timedelta(seconds=max_age)
        if (now or datetime.now(UTC)) - datetime.fromisoformat(stamp) > max_age:
            return None
    return hit["obj"]


def cache_put(key: str, obj, now: datetime | None = None) -> None:
    """Store `obj` (anything JSON can encode) under `key`, stamped with the time."""
    storage.write_json({"saved_at": (now or datetime.now(UTC)).isoformat(), "obj": obj}, _uri(key))
