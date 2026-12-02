"""India pages' JSON (src/india_dashboard_snapshot.py): on small shared tables, plus Jamal's real strategy log."""
import json

import pandas as pd

from src import india_dashboard_snapshot as ids

NAMES = {"AAA.NS": {"short_name": "Alpha"}, "BBB.NS": {"short_name": "Beta"}, "CCC.NS": {"short_name": "Gamma"}}
W1, W2, TODAY = pd.Timestamp("2026-11-16"), pd.Timestamp("2026-11-23"), pd.Timestamp("2026-11-30")


def table(rows, as_of=False):
    """Shared-table rows: (ticker, market, week, value, baseline, spike)."""
    d = pd.DataFrame(rows, columns=["ticker", "market", "week", "value", "baseline", "spike"]).assign(source="wikipedia")
    d["ratio"] = d["value"] / d["baseline"]
    return d.assign(as_of=d["week"]) if as_of else d


CURRENT = table([("AAA.NS", "india", TODAY, 300.0, 100.0, True), ("BBB.NS", "india", TODAY, 50.0, 100.0, False),
                 ("AAA.HK", "hk", TODAY, 900.0, 100.0, True)], as_of=True)
WEEKLY = table([("AAA.NS", "india", W1, 100.0, 100.0, False), ("AAA.NS", "india", W2, 250.0, 100.0, True),
                ("BBB.NS", "india", W2, 90.0, 100.0, False), ("ZZZ.NS", "us", W2, 999.0, 1.0, True)])


def test_now_lists_every_tracked_stock_with_its_india_rows_only():
    d = ids.now(CURRENT, WEEKLY, NAMES)
    assert d["as_of"] == "2026-11-30" and d["weeks"] == ["2026-11-16", "2026-11-23"]
    assert d["tracked"] == 3 and d["with_attention"] == 2
    a, b, c = d["rows"]
    assert (a["ticker"], a["ratio"], a["spike"]) == ("AAA", 3.0, True)
    assert a["weeks"] == [{"ratio": 1.0, "spike": False}, {"ratio": 2.5, "spike": True}]
    assert b["weeks"][0] == {"ratio": None, "spike": False}          # no row that week: missing, not zero
    assert c["views"] is None and c["ratio"] is None                 # no article: shown, without numbers
    json.dumps(d, allow_nan=False)


def test_spikes_are_the_flagged_india_weeks_newest_first_then_the_last_7_days():
    d = ids.spikes(CURRENT, WEEKLY, NAMES)
    assert [(r["ticker"], r["period"]) for r in d["weekly"]] == [("AAA", "2026-11-23")]
    assert [(r["ticker"], r["period"]) for r in d["current"]] == [("AAA", "7 days to 2026-11-30")]
    assert d["rule"]["ratio"] == ids.config.spike_rule()["ratio"]


def test_strategies_keep_jamals_numbers_and_labels_unchanged():
    log = pd.read_csv(ids.STRATEGY_LOG)
    d = ids.strategies(log)
    assert len(d["rows"]) == len(log) == 10
    strev = next(r for r in d["rows"] if r["id"] == "academic_strev")
    row = log[log["registry_id"] == "academic_strev"].iloc[0]
    assert strev["sharpe"] == row["net_annualized_daily_sharpe"] and strev["net_return"] == row["net_cumulative_return"]
    assert "PROVISIONAL" in strev["status"] and strev["pm_decision"] == row["final_pm_decision"]
    # the two non-evaluable factors have no numbers, never zeros
    blank = [r for r in d["rows"] if r["sharpe"] is None]
    assert len(blank) == 2 and all(r["ic"] is None and r["net_return"] is None for r in blank)
    assert d["benchmark"]["net_return"] == row["benchmark_cumulative_return"]
    json.dumps(d, allow_nan=False)


def test_write_puts_the_four_files_under_api_in(tmp_path, monkeypatch):
    monkeypatch.setattr(ids.storage, "read_parquet", lambda uri: CURRENT if "wiki_current" in uri else WEEKLY)
    monkeypatch.setattr(ids, "india_names", lambda: NAMES)
    meta = ids.write(tmp_path, root="s3://example")
    assert meta["files"] == ["now", "spikes", "status", "strategies"] and meta["stocks"] == 2
    status = json.loads((tmp_path / "api" / "in" / "status.json").read_text())
    assert status["tracked"] == 3 and status["sources"][0]["through"] == "2026-11-30"
