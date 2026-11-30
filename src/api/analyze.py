"""The any-stock search endpoints (final-week contract, "/analyze API"). Dashboard-only; never goes upstream.

    POST /analyze                               {"ticker": "nvda", "market": "us"}
        200 + the full result if one is cached and fresh (6 hours), else 202 {"job_id", "status": "queued"}
    GET  /analyze/{job_id}                      {"status", "progress", "step"}, plus "result" once done
    GET  /analyze/{ticker}/spike/{week}?market= Part 2 for one spike week, computed and cached if missing

Unknown tickers answer 404 {"error": "unknown_ticker"}; a price-provider outage while checking an India
symbol answers 503 {"error": "lookup_unavailable"} (try again). Weeks after the Oct 31, 2026 cutoff come back with
research_grade: false; the research endpoints keep their own holdout guard. See src/analyze/job.py.
"""
from __future__ import annotations

import json
import os
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.analyze import job
from src.analyze.cache import FOREVER, RESULT_AGE, cache_get
from src.markets.errors import SymbolLookupUnavailable
from src.resolve import UnknownTicker, normalize

router = APIRouter(tags=["analyze"])


class AnalyzeRequest(BaseModel):
    """POST /analyze body."""
    ticker: str
    market: Literal["us", "in", "hk"]


def _unknown() -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": "unknown_ticker"})


def _unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content={"error": "lookup_unavailable"})


@router.post("/analyze")
def start(req: AnalyzeRequest):
    """A fresh cached result (200), or a new job (202)."""
    try:
        ticker, _ = normalize(req.ticker, req.market)
    except UnknownTicker:
        return _unknown()
    except SymbolLookupUnavailable:
        return _unavailable()
    if (hit := cache_get(job.result_key(req.market, ticker), RESULT_AGE)) is not None:
        return JSONResponse(status_code=200, content=hit)
    queued = job.submit(ticker, req.market)
    return JSONResponse(status_code=202, content={"job_id": queued["job_id"], "status": "queued"})


@router.get("/analyze/{job_id}")
def status(job_id: str):
    """The job's status and progress; its result once done; 404 for an unknown job or ticker."""
    state = job.read_job(job_id)
    if state is None:
        return JSONResponse(status_code=404, content={"error": "unknown_job"})
    if state.get("error") == "unknown_ticker":
        return _unknown()
    out = {k: state.get(k) for k in ("job_id", "status", "progress", "step", "error")}
    if state["status"] == "done":
        out["result"] = cache_get(state["result_key"], FOREVER)
    return out


@router.get("/analyze/{ticker}/spike/{week}")
def spike(ticker: str, week: str, market: Literal["us", "in", "hk"] = "us"):
    """Part 2 for one of an analysed stock's spike weeks (the worker Lambda computes it on AWS)."""
    worker = os.getenv("ANALYZE_WORKER_FUNCTION")
    if worker:
        import boto3
        r = boto3.client("lambda").invoke(FunctionName=worker, InvocationType="RequestResponse",
                                          Payload=json.dumps({"spike": {"ticker": ticker, "market": market,
                                                                        "week": week}}))
        out = json.loads(r["Payload"].read())
        if out.get("ok"):
            return out["part2"]
        error = out.get("error")
    else:
        try:
            return job.spike_for_week(ticker, market, week)
        except UnknownTicker:
            error = "unknown_ticker"
        except SymbolLookupUnavailable:
            return _unavailable()
        except KeyError as e:
            error = e.args[0]
    return JSONResponse(status_code=404, content={"error": error})
