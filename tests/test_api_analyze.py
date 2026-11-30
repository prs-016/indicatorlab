"""/analyze endpoints and job runner (src/api/analyze.py, src/analyze/job.py): everything mocked."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.analyze import cache, job
from src.api import analyze
from src.resolve import UnknownTicker

STOCK = {"ticker": "NVDA", "market": "us", "yf_symbol": "NVDA", "name": "Nvidia", "short_name": "Nvidia",
         "aliases": ["Nvidia", "$NVDA"], "ambiguous_name": False, "wiki": {"en": "Nvidia", "hi": None, "zh": None},
         "subreddits": {"company": [], "market": ["stocks"]}, "tracked": True, "source": "local_list"}


def series(source, counts, start="2026-08-24"):
    import pandas as pd
    return {"source": source, "weeks": [{"week": str((pd.Timestamp(start) + pd.Timedelta(weeks=i)).date()),
                                         "count": c, "days_covered": 7} for i, c in enumerate(counts)]}


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.delenv("INDICATORLAB_CACHE", raising=False)
    monkeypatch.delenv("ANALYZE_WORKER_FUNCTION", raising=False)
    monkeypatch.setenv("INDICATORLAB_DATA", str(tmp_path))
    calls = {"resolve": 0, "explain": 0}

    def resolve(ticker, market):
        calls["resolve"] += 1
        if ticker.upper() == "ZZZZZ":
            raise UnknownTicker(ticker)
        return STOCK
    monkeypatch.setattr(job, "resolve", resolve)
    monkeypatch.setattr(job, "reddit_weekly_counts", lambda s: series("reddit", [40] * 8 + [40, 200, 60]))
    monkeypatch.setattr(job, "wiki_weekly_views", lambda s: series("wikipedia", [5000] * 8 + [5000, 30000, 6000]))
    monkeypatch.setattr(job, "weekly_prices", lambda s: {"weeks": [
        {"week": "2026-10-26", "close": 180.0, "return": -0.05, "index_return": 0.01}]})
    monkeypatch.setattr(job, "reddit_spike_posts", lambda s, w: {"n_fetched": 3, "n_scored": 3, "posts": []})
    monkeypatch.setattr(job, "wiki_spike_edits", lambda s, w: {"n_edits": 1, "n_scored": 0, "edits": []})

    def explain(stock, part2, numbers):
        calls["explain"] += 1
        return {"status": "ok", "summary": "CEO news.", "drivers": []}
    monkeypatch.setattr("src.analyze.explain.explain", explain)
    monkeypatch.setattr(job._POOL, "submit", lambda fn, *a: fn(*a))      # run jobs inline
    app = FastAPI()
    app.include_router(analyze.router)
    return TestClient(app), calls


def test_new_ticker_returns_202_then_done_with_the_result(api):
    client, calls = api
    r = client.post("/analyze", json={"ticker": "nvda", "market": "us"})
    assert r.status_code == 202 and r.json()["status"] == "queued"
    done = client.get(f"/analyze/{r.json()['job_id']}").json()
    assert (done["status"], done["progress"], done["step"]) == ("done", 100, "done")
    res = done["result"]
    assert res["spike_weeks"] == ["2026-10-26"] and list(res["part2"]) == ["2026-10-26"]
    p2 = res["part2"]["2026-10-26"]
    assert p2["price"] == {"return": -0.05, "index_return": 0.01} and p2["research_grade"] is False
    assert p2["explanation"]["status"] == "ok" and calls["explain"] == 1
    assert res["part1"]["summary"].startswith("Reddit chatter is") and "Wikipedia views are" in res["part1"]["summary"]


def test_cached_fresh_result_returns_200_without_a_job(api):
    client, calls = api
    client.get(f"/analyze/{client.post('/analyze', json={'ticker': 'NVDA', 'market': 'us'}).json()['job_id']}")
    r = client.post("/analyze", json={"ticker": "$NVDA", "market": "us"})
    assert r.status_code == 200 and r.json()["stock"]["ticker"] == "NVDA" and calls["resolve"] == 1


def test_unknown_ticker_is_404(api):
    client, _ = api
    r = client.post("/analyze", json={"ticker": "ZZZZZ", "market": "us"})
    assert r.status_code == 202
    assert client.get(f"/analyze/{r.json()['job_id']}").status_code == 404
    bad = client.post("/analyze", json={"ticker": "!!", "market": "hk"})
    assert bad.status_code == 404 and bad.json() == {"error": "unknown_ticker"}
    assert client.get("/analyze/nope").json() == {"error": "unknown_job"}


def test_india_provider_outage_is_503_and_retryable(api, monkeypatch):
    from src.markets import errors
    def outage(ticker, market):
        raise errors.SymbolLookupUnavailable(ticker)
    monkeypatch.setattr(analyze, "normalize", outage)
    r = api[0].post("/analyze", json={"ticker": "500325", "market": "in"})
    assert r.status_code == 503 and r.json() == {"error": "lookup_unavailable"}


def test_one_source_failing_keeps_the_rest(api, monkeypatch):
    client, _ = api
    def broken(stock):
        raise ImportError("no module src.reddit.on_demand")
    monkeypatch.setattr(job, "reddit_weekly_counts", broken)
    res = client.get(f"/analyze/{client.post('/analyze', json={'ticker': 'NVDA', 'market': 'us'}).json()['job_id']}")
    part1 = res.json()["result"]["part1"]
    assert part1["reddit"]["status"] == "error" and part1["wikipedia"]["status"] == "ok"
    assert res.json()["result"]["spike_weeks"] == ["2026-10-26"]                 # Wikipedia's spike still found


def test_lazy_spike_week_and_its_errors(api):
    client, calls = api
    client.get(f"/analyze/{client.post('/analyze', json={'ticker': 'NVDA', 'market': 'us'}).json()['job_id']}")
    r = client.get("/analyze/NVDA/spike/2026-10-26?market=us")
    assert r.status_code == 200 and r.json()["week"] == "2026-10-26" and calls["explain"] == 1   # cached
    assert client.get("/analyze/NVDA/spike/2026-09-07?market=us").json() == {"error": "not_a_spike_week"}


def test_stuck_job_reads_as_timeout(api):
    old = datetime.now(UTC) - timedelta(minutes=6)
    cache.cache_put(job.job_key("j1"), {"job_id": "j1", "status": "running",
                                        "updated_at": old.strftime("%Y-%m-%dT%H:%M:%SZ")})
    stuck = job.read_job("j1")
    assert stuck["status"] == "error" and stuck["error"] == "timeout"


def test_rate_limited_explanation_is_retried_on_the_next_read(api, monkeypatch):
    client, calls = api
    monkeypatch.setattr("src.analyze.explain.explain", lambda *a: (calls.__setitem__("explain", calls["explain"] + 1),
                                                                   {"status": "queued"})[1])
    client.get(f"/analyze/{client.post('/analyze', json={'ticker': 'NVDA', 'market': 'us'}).json()['job_id']}")
    client.get("/analyze/NVDA/spike/2026-10-26?market=us")
    assert calls["explain"] == 2


def test_a_past_week_with_a_failed_source_is_recomputed_after_6_hours(api):
    # a breakdown saved while Reddit was failing must not be kept forever (RELIANCE, 2026-11-29)
    client, calls = api
    client.get(f"/analyze/{client.post('/analyze', json={'ticker': 'NVDA', 'market': 'us'}).json()['job_id']}")
    key, now = job.part2_key("us", "NVDA", "2026-10-26"), datetime.now(UTC)
    good = cache.cache_get(key, None)
    failed = {**good, "reddit": {"status": "error", "error": "reddit posts: rate limited"}}
    cache.cache_put(key, failed, now=now - timedelta(hours=1))
    assert client.get("/analyze/NVDA/spike/2026-10-26?market=us").json()["reddit"]["status"] == "error"   # still fresh
    cache.cache_put(key, failed, now=now - timedelta(hours=7))
    assert client.get("/analyze/NVDA/spike/2026-10-26?market=us").json()["reddit"]["n_scored"] == 3       # recomputed
    cache.cache_put(key, good, now=now - timedelta(days=30))
    before = calls["explain"]
    client.get("/analyze/NVDA/spike/2026-10-26?market=us")
    assert calls["explain"] == before                                  # a complete past week stays cached for good
