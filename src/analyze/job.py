"""The /analyze job runner: resolve -> weekly series -> Part 1 metrics -> Part 2 for the latest spike week.

POST /analyze creates a job (analyze/jobs/{job_id}.json) and hands it to a runner. Locally that is a
thread pool, as the final-week instructions describe. On AWS the API is a Lambda, which freezes
background threads once it has answered, and has no torch for FinBERT; there ANALYZE_WORKER_FUNCTION
names a worker Lambda (the same code, with FinBERT) that the API invokes asynchronously. Job state lives
in the cache (S3), so a restart never leaves the page hanging: a job not updated for 5 minutes reads
as status "error", error "timeout".

Progress (contract): resolve 10, counts 40, metrics 55, Part 2 of the latest spike week 85, done 100.
Each stage's time is logged. Older spike weeks' Part 2 is computed lazily by part2_for_week.

Reddit comes from Joshua's src/reddit/on_demand.py (saved posts plus Arctic Shift's keyword search); if it
fails, that source reports status "error" and the rest of the result still fills in. Weekly prices come
from yfinance.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pandas as pd

from src import config
from src.analyze import metrics
from src.analyze.cache import (
    CURRENT_WEEK_AGE,
    FOREVER,
    cache_get,
    cache_put,
)
from src.markets.errors import SymbolLookupUnavailable
from src.resolve import UnknownTicker, resolve
from src.wiki_on_demand import wiki_spike_edits, wiki_weekly_views

log = logging.getLogger("analyze.job")

WORKERS = 4                         # jobs run at once in the local thread pool (contract, M5 step 2)
STALE_JOB = timedelta(minutes=5)    # a job not updated for this long reads as a timeout
PRICE_PERIOD = "3y"                 # yfinance history for the price panel (covers 104 weeks + baseline)
PROGRESS = {"resolve": 10, "counts": 40, "metrics": 55, "part2": 85, "done": 100}
_POOL = ThreadPoolExecutor(max_workers=WORKERS)


# ---------------------------------------------------------------- keys and job state
def result_key(market: str, ticker: str) -> str:
    """Cache key of a full result."""
    return f"analyze/result/{market}/{ticker}.json"


def part2_key(market: str, ticker: str, week: str) -> str:
    """Cache key of one spike week's Part 2."""
    return f"analyze/part2/{market}/{ticker}/{week}.json"


def job_key(job_id: str) -> str:
    """Cache key of a job's state."""
    return f"analyze/jobs/{job_id}.json"


def now_iso() -> str:
    """Current UTC time, ISO format with a Z."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def update_job(job_id: str, **fields) -> dict:
    """Merge `fields` into the job's state, stamp updated_at, and save it."""
    job = {**(cache_get(job_key(job_id), FOREVER) or {"job_id": job_id}), **fields, "updated_at": now_iso()}
    cache_put(job_key(job_id), job)
    return job


def read_job(job_id: str, now: datetime | None = None) -> dict | None:
    """The job's state; a queued or running job not updated for STALE_JOB reads as a timeout."""
    job = cache_get(job_key(job_id), FOREVER)
    if job and job.get("status") in ("queued", "running"):
        updated = datetime.strptime(job["updated_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        if (now or datetime.now(UTC)) - updated > STALE_JOB:
            job = {**job, "status": "error", "error": "timeout"}
    return job


# ---------------------------------------------------------------- sources
def reddit_weekly_counts(stock: dict) -> dict:
    """Joshua's weekly Reddit series (contract format). Imported here so the API image, which never runs
    the job, does not load his module's FinBERT dependencies."""
    from src.reddit.on_demand import reddit_weekly_counts as joshua
    return joshua(stock)


def reddit_spike_posts(stock: dict, week: str) -> dict:
    """Joshua's Part 2 reddit block for one week (FinBERT-scored top posts)."""
    from src.reddit.on_demand import reddit_spike_posts as joshua
    return joshua(stock, week)


def weekly_prices(stock: dict) -> dict:
    """{"weeks": [{"week", "close", "return", "index_return"}]}: Monday-labelled weekly closes and returns
    of the stock and its market's benchmark (config `benchmark`), last 104 weeks plus the current one."""
    import yfinance
    bench = config.benchmark({"us": "US", "in": "IN", "hk": "HK"}[stock["market"]])
    raw = yfinance.download([stock["yf_symbol"], bench], period=PRICE_PERIOD, interval="1d", auto_adjust=True,
                            progress=False)["Close"]
    if raw[stock["yf_symbol"]].dropna().empty:
        raise ValueError(f"no prices for {stock['yf_symbol']}")
    raw.index = pd.DatetimeIndex(raw.index).tz_localize(None)
    weekly = raw.groupby(raw.index - pd.to_timedelta(raw.index.dayofweek, unit="D")).last()
    ret = weekly.pct_change(fill_method=None)
    rows = [{"week": str(w.date()), "close": _num(weekly.at[w, stock["yf_symbol"]]),
             "return": _num(ret.at[w, stock["yf_symbol"]]), "index_return": _num(ret.at[w, bench])}
            for w in weekly.index[-(config.load()["analyze"]["history_weeks"] + 1):]]
    return {"weeks": rows}


def _num(x) -> float | None:
    return None if pd.isna(x) else float(x)


def _guard(name: str, fn, *args) -> dict:
    """Run one source; a failure becomes {"status": "error", "error": ...} so the others still show."""
    t0 = time.monotonic()
    try:
        out = fn(*args)
    except ImportError as e:
        log.warning("%s could not be imported: %s", name, e)
        out = {"status": "error", "error": f"{name}: module could not be imported ({e})"[:200]}
    except Exception as e:  # noqa: BLE001 - any source failure is reported, never fatal to the job
        log.warning("%s failed: %s", name, e)
        out = {"status": "error", "error": f"{type(e).__name__}: {e}"}
    log.info("%s: %.1fs", name, time.monotonic() - t0)
    return out


# ---------------------------------------------------------------- Part 1 and Part 2
def build_part1(reddit: dict, wiki: dict, prices: dict) -> dict:
    """Part 1 from the three sources (each may be an error block)."""
    def block(series):
        if series.get("status") in ("error", "no_article"):
            return {"status": series["status"], "error": series.get("error"), "current": {}, "weeks": []}
        return metrics.source_metrics(series)
    part1 = {"reddit": block(reddit), "wikipedia": block(wiki),
             "price": prices if "weeks" in prices else {**prices, "weeks": []}}
    if "local" in wiki:
        part1["wiki_local"] = {"source": wiki["local"]["source"], **block(wiki["local"])}
    part1["summary"] = metrics.build_summary(part1)
    return part1


def _week_value(block: dict, week: str, field: str):
    return next((r.get(field) for r in block.get("weeks", []) if r["week"] == week), None)


def part2(stock: dict, week: str, part1: dict, explain_fn=None) -> dict:
    """The Part 2 object for one spike week (reddit, wikipedia, price, explanation, research_grade)."""
    with ThreadPoolExecutor(2) as pool:
        reddit = pool.submit(_guard, "reddit posts", reddit_spike_posts, stock, week)
        wiki = pool.submit(_guard, "wikipedia edits", wiki_spike_edits, stock, week)
        reddit, wiki = reddit.result(), wiki.result()
    out = {"week": week, "reddit": reddit, "wikipedia": wiki,
           "price": {"return": _week_value(part1["price"], week, "return"),
                     "index_return": _week_value(part1["price"], week, "index_return")},
           "research_grade": metrics.research_grade(week)}
    if explain_fn is None:
        from src.analyze.explain import explain as explain_fn
    numbers = {"reddit_ratio": _week_value(part1["reddit"], week, "ratio"),
               "wikipedia_ratio": _week_value(part1["wikipedia"], week, "ratio")}
    out["explanation"] = _guard("gemini", explain_fn, stock, out, numbers)
    return out


def _has_error(p2: dict) -> bool:
    """True if a source of this Part 2 failed (Reddit, Wikipedia or the explanation)."""
    return any((p2.get(k) or {}).get("status") == "error" for k in ("reddit", "wikipedia", "explanation"))


def part2_cached(stock: dict, week: str, part1: dict, explain_fn=None) -> dict:
    """Part 2 from the cache, else computed. A finished week is kept forever once every source worked; one
    with a failed source expires like the current week (6 hours), so an outage is never cached for good."""
    key = part2_key(stock["market"], stock["ticker"], week)
    finished = pd.Timestamp(week) + pd.Timedelta(days=7) <= pd.Timestamp(datetime.now(UTC).date())
    hit = cache_get(key, FOREVER if finished else CURRENT_WEEK_AGE)
    if hit is not None and finished and _has_error(hit):
        hit = cache_get(key, CURRENT_WEEK_AGE)
    # an explanation that was rate-limited ("queued") is retried on the next read
    if hit is not None and hit.get("explanation", {}).get("status") != "queued":
        return hit
    out = part2(stock, week, part1, explain_fn)
    cache_put(key, out)
    return out


def analyze(ticker: str, market: str, job_id: str | None = None, explain_fn=None) -> dict:
    """The full result for one stock (contract shape), updating the job's progress as it goes."""
    step = (lambda name, **kw: update_job(job_id, status="running", step=name, progress=PROGRESS[name], **kw)) \
        if job_id else (lambda name, **kw: None)
    t0 = time.monotonic()
    stock = resolve(ticker, market)
    step("resolve")
    with ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(_guard, "reddit counts", reddit_weekly_counts, stock),
                   pool.submit(_guard, "wikipedia views", wiki_weekly_views, stock),
                   pool.submit(_guard, "prices", weekly_prices, stock)]
        reddit, wiki, prices = (f.result() for f in futures)
    step("counts")
    part1 = build_part1(reddit, wiki, prices)
    weeks = metrics.spike_weeks(part1, config.load()["analyze"]["max_spike_weeks"])
    step("metrics")
    result = {"stock": stock, "as_of": now_iso(), "part1": part1, "spike_weeks": weeks, "part2": {}}
    if weeks:
        result["part2"][weeks[0]] = part2_cached(stock, weeks[0], part1, explain_fn)
    step("part2")
    cache_put(result_key(stock["market"], stock["ticker"]), result)
    log.info("analyze %s %s: %.1fs", market, stock["ticker"], time.monotonic() - t0)
    return result


# ---------------------------------------------------------------- running jobs
def run_job(job_id: str, ticker: str, market: str) -> None:
    """Run one job to the end, recording done or the error in its state."""
    try:
        result = analyze(ticker, market, job_id)
        update_job(job_id, status="done", step="done", progress=PROGRESS["done"],
                   result_key=result_key(result["stock"]["market"], result["stock"]["ticker"]))
    except UnknownTicker:
        update_job(job_id, status="error", error="unknown_ticker")
    except SymbolLookupUnavailable:
        update_job(job_id, status="error", error="lookup_unavailable")
    except Exception as e:  # the page shows the error card with a retry button
        log.exception("job %s failed", job_id)
        update_job(job_id, status="error", error=f"{type(e).__name__}: {e}")


def submit(ticker: str, market: str) -> dict:
    """Create a queued job and start it: the worker Lambda on AWS, the local thread pool otherwise."""
    job_id = uuid.uuid4().hex
    job = update_job(job_id, status="queued", progress=0, step="queued", ticker=ticker, market=market,
                     created_at=now_iso())
    worker = os.getenv("ANALYZE_WORKER_FUNCTION")
    if worker:
        import boto3
        boto3.client("lambda").invoke(FunctionName=worker, InvocationType="Event",
                                      Payload=json.dumps({"job_id": job_id, "ticker": ticker, "market": market}))
    else:
        _POOL.submit(run_job, job_id, ticker, market)
    return job


def spike_for_week(ticker: str, market: str, week: str) -> dict:
    """Part 2 of one listed spike week of an already analysed stock (lazy, cached).

    Raises KeyError("no_result") if the stock hasn't been analysed, KeyError("not_a_spike_week") if the
    week isn't one of its spike weeks. On AWS the API runs this through the worker Lambda.
    """
    stock = resolve(ticker, market)
    result = cache_get(result_key(stock["market"], stock["ticker"]), FOREVER)
    if result is None:
        raise KeyError("no_result")
    if week not in result["spike_weeks"]:
        raise KeyError("not_a_spike_week")
    return part2_cached(stock, week, result["part1"])


def lambda_handler(event: dict, context: object) -> dict:
    """Worker Lambda entry: {"job_id", "ticker", "market"} runs a job; {"spike": {...}} returns one Part 2."""
    logging.getLogger().setLevel(logging.INFO)
    if "spike" in event:
        s = event["spike"]
        try:
            return {"ok": True, "part2": spike_for_week(s["ticker"], s["market"], s["week"])}
        except (KeyError, UnknownTicker) as e:
            return {"ok": False, "error": e.args[0] if isinstance(e, KeyError) else "unknown_ticker"}
        except SymbolLookupUnavailable:
            return {"ok": False, "error": "lookup_unavailable"}
    run_job(event["job_id"], event["ticker"], event["market"])
    return {"job_id": event["job_id"]}
