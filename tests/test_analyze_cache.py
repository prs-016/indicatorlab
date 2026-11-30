"""The /analyze JSON cache (src/analyze/cache.py) on local disk: no AWS."""
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from src.analyze import cache

NOW = datetime(2026, 11, 22, 12, tzinfo=UTC)


def test_local_round_trip_and_freshness(tmp_path, monkeypatch):
    monkeypatch.delenv("INDICATORLAB_CACHE", raising=False)
    monkeypatch.setenv("INDICATORLAB_DATA", str(tmp_path))
    cache.cache_put("analyze/resolve/us/NVDA.json", {"ticker": "NVDA"}, now=NOW)
    assert (tmp_path / "analyze" / "resolve" / "us" / "NVDA.json").exists()
    key = "analyze/resolve/us/NVDA.json"
    assert cache.cache_get(key, cache.RESOLVE_AGE, now=NOW + timedelta(days=29)) == {"ticker": "NVDA"}
    assert cache.cache_get(key, cache.RESOLVE_AGE, now=NOW + timedelta(days=31)) is None
    assert cache.cache_get(key, cache.FOREVER, now=NOW + timedelta(days=999)) == {"ticker": "NVDA"}
    assert cache.cache_get("analyze/resolve/us/MISSING.json", cache.FOREVER) is None


def test_root_prefers_local_flag_then_data_then_bucket(monkeypatch):
    monkeypatch.setenv("INDICATORLAB_CACHE", "local")
    monkeypatch.setenv("INDICATORLAB_DATA", "s3://somewhere")
    assert cache.root().endswith("/data")
    monkeypatch.delenv("INDICATORLAB_CACHE")
    assert cache.root() == "s3://somewhere"
    monkeypatch.delenv("INDICATORLAB_DATA")
    monkeypatch.delenv("INDICATORLAB_BUCKET", raising=False)
    assert cache.root() == "s3://indicatorlab-data"


def test_s3_keys_are_percent_encoded_so_arrow_can_parse_them(monkeypatch):
    # Arrow's S3 filesystem rejects a raw Hindi / Chinese title in the URI and decodes the escapes back
    monkeypatch.delenv("INDICATORLAB_CACHE", raising=False)
    monkeypatch.setenv("INDICATORLAB_DATA", "s3://indicatorlab-data")
    for title in ("腾讯", "रिलायन्स_इण्डस्ट्रीज़", "Who?", "AT&T"):
        uri = cache._uri(f"analyze/wiki_views/xx/{title}.json")
        assert uri.isascii() and "?" not in uri and unquote(uri) == f"s3://indicatorlab-data/analyze/wiki_views/xx/{title}.json"
    monkeypatch.setenv("INDICATORLAB_DATA", "/tmp/cache")
    assert cache._uri("analyze/wiki_views/zh/腾讯.json") == "/tmp/cache/analyze/wiki_views/zh/腾讯.json"   # local: unchanged


def test_ages_in_seconds_and_the_old_field_name_both_work(tmp_path, monkeypatch):
    # Joshua's on_demand passes seconds; objects cached before the rename carry "cached_at"
    monkeypatch.setenv(cache.CACHE_ENV, "local")
    monkeypatch.setattr(cache, "LOCAL_ROOT", tmp_path)
    cache.cache_put("analyze/reddit_counts/us/NVDA.json", {"n": 1}, now=NOW)
    assert cache.cache_get("analyze/reddit_counts/us/NVDA.json", 6 * 3600, now=NOW + timedelta(hours=5)) == {"n": 1}
    assert cache.cache_get("analyze/reddit_counts/us/NVDA.json", 6 * 3600, now=NOW + timedelta(hours=7)) is None
    old = tmp_path / "analyze" / "result" / "us" / "NVDA.json"
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({"cached_at": NOW.isoformat(), "obj": {"old": True}}))
    assert cache.cache_get("analyze/result/us/NVDA.json", cache.RESULT_AGE, now=NOW + timedelta(hours=1)) == {"old": True}
