"""India versions of the team dashboard's pages, as static JSON for the hosted site (frontend/india_market/).

Joshua's dashboard has US pages and, through his HK module (src/hk_dashboard/snapshot.py), Hong Kong ones.
This writes the India equivalents from the shared tables the daily Wikipedia job keeps fresh, so the browser
only reads files:
    api/in/now.json         NIFTY 100 stocks: trailing-7-day Wikipedia views against normal + the full weeks
                            since the research cutoff (their ratio and spike flag)
    api/in/spikes.json      weekly Wikipedia spikes in those weeks (the live spike rule) and today's flags
    api/in/strategies.json  Jamal's ten India strategies (india_research/submission/...strategy_log.csv),
                            PROVISIONAL backtests shown with that label; final PM decisions are pending
    api/in/status.json      what each source holds and when it was built
Live NSE quotes are not written here: the page reads them from the API's /live/india when it opens.
India has no Reddit rows in the shared tables, so these pages are Wikipedia only, like Hong Kong's.

    .venv/bin/python -m src.india_dashboard_snapshot build/team_dashboard_snapshot [--root s3://indicatorlab-data]
"""
import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from src import config, storage
from src.markets.india_symbols import india_names
from src.wiki_pipeline import ROOT

SHARED_ROOT = "s3://indicatorlab-data"
MARKET = "india"            # the shared tables' market value
STRATEGY_LOG = ROOT / "india_research" / "submission" / "india_review_v1_20261101" / "strategy_log.csv"
# Jamal's backtest setup, from docs/india_backtesting_methodology.md ("Configurable baseline" table)
STRATEGY_SETUP = ("Eight assigned NSE stocks, 2021-01-04 to 2024-12-31; each week holds the top two scores, "
                  "long only, 10 bps per unit traded; benchmark Nifty 50 (^NSEI).")


def _num(v):
    """A JSON-safe float: None for missing, NaN or infinite values."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _india_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Wikipedia rows of the India market, with a plain datetime `week`."""
    out = frame[(frame["market"] == MARKET) & (frame.get("source", "wikipedia") == "wikipedia")].copy()
    out["week"] = pd.to_datetime(out["week"]).dt.tz_localize(None)
    return out


def now(current: pd.DataFrame, weekly: pd.DataFrame, names: dict) -> dict:
    """Every tracked India stock: trailing-7-day views against its normal, and the recent weekly ratios."""
    cur = {r["ticker"]: r for r in _india_rows(current).to_dict("records")}
    wk = _india_rows(weekly)
    weeks = sorted(wk["week"].unique())
    by = {(r["ticker"], r["week"]): r for r in wk.to_dict("records")}
    rows = []
    for ticker, meta in names.items():
        c = cur.get(ticker, {})
        rows.append({"ticker": ticker.removesuffix(".NS"), "name": meta["short_name"],
                     "views": _num(c.get("value")), "baseline": _num(c.get("baseline")),
                     "ratio": _num(c.get("ratio")), "spike": bool(c.get("spike", False)),
                     "weeks": [{"ratio": _num(by.get((ticker, w), {}).get("ratio")),
                                "spike": bool(by.get((ticker, w), {}).get("spike", False))} for w in weeks]})
    as_of = max((pd.Timestamp(v) for v in _india_rows(current).get("as_of", []) if pd.notna(v)), default=None)
    return {"as_of": as_of.date().isoformat() if as_of is not None else None,
            "weeks": [pd.Timestamp(w).date().isoformat() for w in weeks],
            "tracked": len(names), "with_attention": len(cur), "rows": rows}


def spikes(current: pd.DataFrame, weekly: pd.DataFrame, names: dict) -> dict:
    """Weekly spikes in the recent weeks (newest first), then today's trailing-7-day flags."""
    def rows(frame, period):
        return [{"ticker": r["ticker"].removesuffix(".NS"), "name": names.get(r["ticker"], {}).get("short_name", r["ticker"]),
                 "period": period(r), "views": _num(r["value"]), "baseline": _num(r["baseline"]), "ratio": _num(r["ratio"])}
                for r in frame[frame["spike"].fillna(False).astype(bool)].sort_values(["week", "ratio"], ascending=False)
                .to_dict("records")]
    return {"rule": config.spike_rule(),
            "weekly": rows(_india_rows(weekly), lambda r: r["week"].date().isoformat()),
            "current": rows(_india_rows(current), lambda r: f"7 days to {pd.Timestamp(r['as_of']).date().isoformat()}")}


def strategies(log: pd.DataFrame) -> dict:
    """Jamal's ten India strategies and their PROVISIONAL backtest results, with the benchmark's."""
    first = log.iloc[0]
    rows = [{"id": r["registry_id"], "what": r["signal_explanation"], "status": r["evaluation_status"],
             "ic": _num(r["mean_execution_aligned_rank_ic"]), "sharpe": _num(r["net_annualized_daily_sharpe"]),
             "net_return": _num(r["net_cumulative_return"]),
             "vs_benchmark_pp": _num(r["return_minus_benchmark_percentage_points"]),
             "recommendation": r["recommendation_display"], "pm_decision": r["final_pm_decision"]}
            for r in log.to_dict("records")]
    return {"rows": rows, "setup": STRATEGY_SETUP,
            "benchmark": {"name": "Nifty 50 (^NSEI)", "net_return": _num(first["benchmark_cumulative_return"]),
                          "sharpe": _num(log["benchmark_daily_annualized_sharpe"].dropna().iloc[0])},
            "reviewed": str(first["evidence_reviewed_utc"]), "source": str(STRATEGY_LOG.relative_to(ROOT))}


def status(current: pd.DataFrame, weekly: pd.DataFrame, names: dict, built_at: str) -> dict:
    """What each India source holds."""
    cur, wk = _india_rows(current), _india_rows(weekly)
    return {"built_at": built_at, "tracked": len(names),
            "sources": [
                {"name": "Wikipedia views, last 7 days", "table": "processed/wiki_current.parquet",
                 "stocks": int(cur["ticker"].nunique()), "through": cur["week"].max().date().isoformat() if len(cur) else None},
                {"name": "Wikipedia views, recent weeks", "table": "processed/wiki_weekly_recent.parquet",
                 "stocks": int(wk["ticker"].nunique()), "through": wk["week"].max().date().isoformat() if len(wk) else None},
                {"name": "Live NSE quotes", "table": "API /live/india (Jamal's collector, market hours)",
                 "stocks": None, "through": "read when the page opens"},
                {"name": "Strategy results (PROVISIONAL)", "table": str(STRATEGY_LOG.relative_to(ROOT)),
                 "stocks": 8, "through": "2024-12-31"},
                {"name": "Reddit", "table": "no India rows in the shared tables", "stocks": 0, "through": None}]}


def write(out: Path, root: str = SHARED_ROOT) -> dict:
    """Write api/in/*.json under `out` from the shared tables at `root`; returns what was written."""
    current = storage.read_parquet(f"{root}/processed/wiki_current.parquet")
    weekly = storage.read_parquet(f"{root}/processed/wiki_weekly_recent.parquet")
    names, built_at = india_names(), datetime.now(UTC).isoformat(timespec="seconds")
    payloads = {"now": now(current, weekly, names), "spikes": spikes(current, weekly, names),
                "strategies": strategies(pd.read_csv(STRATEGY_LOG)),
                "status": status(current, weekly, names, built_at)}
    base = out / "api" / "in"
    base.mkdir(parents=True, exist_ok=True)
    for name, value in payloads.items():
        (base / f"{name}.json").write_text(json.dumps(value, allow_nan=False) + "\n")
    return {"built_at": built_at, "stocks": payloads["now"]["with_attention"], "files": sorted(payloads)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("out", type=Path, help="the dashboard snapshot folder (api/in/ is written inside it)")
    p.add_argument("--root", default=SHARED_ROOT, help="shared data root (S3 URI or local folder)")
    a = p.parse_args()
    print(write(a.out, a.root))
