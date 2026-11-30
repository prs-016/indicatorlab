"""Part 1 metrics (src/analyze/metrics.py) on hand-computed series: no network, no stored tables."""
from datetime import date

import pandas as pd
import pytest

from src.analyze import metrics

RULE = {"ratio": 1.5, "baseline_weeks": 8, "min_weekly_mentions": 20, "min_weekly_views": 2000}


@pytest.fixture(autouse=True)
def cutoff(monkeypatch):
    monkeypatch.setattr(metrics.config, "holdout_start", lambda: date(2026, 11, 1))


def series(counts, source="reddit", start="2026-08-31", last_days=7):
    weeks = [str((pd.Timestamp(start) + pd.Timedelta(weeks=i)).date()) for i in range(len(counts))]
    days = [7] * (len(counts) - 1) + [last_days]
    return {"source": source, "weeks": [{"week": w, "count": c, "days_covered": d}
                                        for w, c, d in zip(weeks, counts, days)]}


def test_hand_computed_ten_week_series():
    # 8 base weeks alternating 25 / 35: mean 30, sample sd 5.345; then a 60 week (2x) and a 30 week
    base = [25, 35, 25, 35, 25, 35, 25, 35]
    out = metrics.source_metrics(series(base + [60, 30]), RULE)
    w9, w10 = out["weeks"][8], out["weeks"][9]
    sd = pd.Series(base).std()                                     # 5.345
    assert w9["baseline"] == 30 and w9["ratio"] == 2.0 and w9["z"] == pytest.approx(30 / sd)
    assert w9["is_spike"] and not w10["is_spike"]
    assert w10["baseline"] == pytest.approx((sum(base[1:]) + 60) / 8)   # the window slides past week 1
    assert all(r["baseline"] is None and not r["is_spike"] for r in out["weeks"][:8])


def test_partial_week_compares_daily_rates():
    # day 2 of the week: 20 posts is below the full-week baseline of 30, but 10/day vs 30/7 is 2.33x
    out = metrics.source_metrics(series([30] * 8 + [20], last_days=2), RULE)
    cur = out["weeks"][-1]
    assert cur["days_covered"] == 2 and cur["ratio"] == pytest.approx(10 / (30 / 7))
    assert cur["is_spike"] and out["current"]["is_spike"]
    # the flat baseline's sd (0) is floored at max(1, 0.1 * 30) = 3
    assert cur["z"] == pytest.approx((10 - 30 / 7) / (3 / 7))


def test_flat_series_uses_the_sd_floor():
    rows = metrics.week_rows(series([100] * 8 + [110])["weeks"], 20, RULE)
    assert rows[-1]["z"] == pytest.approx(10 / 10)                 # floor 0.1 * 100 = 10
    rows = metrics.week_rows(series([2] * 8 + [3])["weeks"], 0, RULE)
    assert rows[-1]["z"] == pytest.approx(1.0)                     # floor 1 when 10% of baseline is smaller


def test_quiet_stock_is_not_enough_chatter_with_no_spikes():
    out = metrics.source_metrics(series([2, 3, 1, 2, 2, 3, 1, 2, 30, 2]), RULE)
    assert out["status"] == "not_enough_chatter"
    assert not any(r["is_spike"] for r in out["weeks"])
    assert metrics.build_summary({"reddit": out}, RULE) == \
        "Not enough Reddit chatter to judge (under 20 mentions a week)."


def test_weeks_after_the_cutoff_are_not_research_grade():
    out = metrics.source_metrics(series([30] * 12, start="2026-09-21"), RULE)
    grade = {r["week"]: r["research_grade"] for r in out["weeks"]}
    assert grade["2026-10-26"] is False and grade["2026-10-19"] is True   # Oct 26 week ends Nov 1
    assert grade["2026-11-02"] is False


def test_weeks_elevated_trend_and_summary():
    reddit = metrics.source_metrics(series([30] * 8 + [36, 48, 60, 72]), RULE)
    cur = reddit["current"]
    assert cur["weeks_elevated"] == 4 and cur["trend"] == "rising"
    wiki = metrics.source_metrics(series([5000] * 8 + [8000], source="wikipedia"), {**RULE})
    text = metrics.build_summary({"reddit": reddit, "wikipedia": wiki}, RULE)
    assert text.startswith(f"Reddit chatter is {cur['ratio']:.1f}× normal and rising for 4 weeks")
    assert text.endswith("Wikipedia views are 1.6× normal.")


def test_trend_is_flat_below_the_slope_threshold_and_falling_otherwise():
    assert metrics.trend([1.0, 1.02, 1.04, 1.06]) == "flat"
    assert metrics.trend([2.0, 1.6, 1.2, 0.8]) == "falling"
    assert metrics.trend([None, 1.5]) == "flat"


def test_spike_weeks_merge_sources_newest_first_and_cap():
    part1 = {"reddit": metrics.source_metrics(series([30] * 8 + [90, 30, 30, 90]), RULE),
             "wikipedia": metrics.source_metrics(series([5000] * 8 + [5000, 9000, 5000, 5000],
                                                        source="wikipedia"), RULE)}
    assert metrics.spike_weeks(part1) == ["2026-11-16", "2026-11-02", "2026-10-26"]
    assert metrics.spike_weeks(part1, limit=1) == ["2026-11-16"]


def test_agreement_lines_up_live_and_stored_flags():
    weeks = pd.date_range("2025-01-06", periods=10, freq="7D")
    stored = pd.DataFrame({"week": weeks, "value": [5000] * 8 + [9000, 5000],
                           "baseline": [None] * 8 + [5000, 5500], "spike": [False] * 8 + [True, False]})
    g = metrics.agreement(stored, RULE)
    assert len(g) == 2 and g["live"].tolist() == [True, False] and (g["live"] == g["stored"]).all()
