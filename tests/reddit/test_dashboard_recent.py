"""The dashboard shows the research weeks and the recent (post-holdout) weeks together."""
import pandas as pd
import pytest

from src.reddit import dashboard_server as ds

TICKERS = ["AAPL", "TSLA"]


def _rows(weeks, ratio, spike=False):
    rows = []
    for week in weeks:
        for ticker in TICKERS:
            for source in ds.SOURCES:
                rows.append({"week": week, "ticker": ticker, "market": "US", "source": source, "posts": 10.0,
                             "baseline": 5.0, "ratio": ratio, "spike": spike, "sentiment_mean": 0.1,
                             "n_scored": 8.0})
    return pd.DataFrame(rows)


@pytest.fixture
def tables(tmp_path, monkeypatch):
    research, recent = tmp_path / "attention_weekly_research.csv", tmp_path / "attention_weekly_recent.csv"
    monkeypatch.setattr(ds, "ATTENTION", research)
    monkeypatch.setattr(ds, "ATTENTION_RECENT", recent)
    monkeypatch.setattr(ds, "PRICES", tmp_path / "no_prices.csv")
    _rows(["2026-10-12", "2026-10-19"], 1.0, spike=True).to_csv(research, index=False)
    return research, recent


def test_recent_weeks_follow_the_research_weeks(tables):
    _, recent = tables
    _rows(["2026-10-26", "2026-11-02"], 2.0).to_csv(recent, index=False)
    w = ds.attention_wide("AAPL")
    assert w["week"].tolist() == ["2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02"]
    assert w["inv_ratio"].tolist() == [1.0, 1.0, 2.0, 2.0]


def test_a_week_in_both_files_keeps_the_recent_row(tables):
    _, recent = tables
    _rows(["2026-10-19", "2026-10-26"], 3.0).to_csv(recent, index=False)
    w = ds.attention_wide("AAPL")
    assert w["week"].tolist() == ["2026-10-12", "2026-10-19", "2026-10-26"]
    assert w.set_index("week").loc["2026-10-19", "inv_ratio"] == 3.0


def test_now_is_the_newest_recent_week_and_older_spikes_stay_listed(tables, monkeypatch):
    _, recent = tables
    monkeypatch.setattr(ds.config, "spike_rule", dict)
    monkeypatch.setattr(ds.settings, "TICKERS", {t: t for t in TICKERS})
    _rows(["2026-10-26", "2026-11-23"], 0.9).to_csv(recent, index=False)
    now = ds.now()
    assert now["week"] == "2026-11-23"
    assert {r["week"] for r in now["rows"]} == {"2026-11-23"}
    assert ds.spike_weeks()["rows"][0]["week"] == "2026-10-19"


def test_without_the_recent_file_only_research_weeks_show(tables):
    w = ds.attention_wide()
    assert w["week"].max() == "2026-10-19"


def test_no_attention_files_gives_an_empty_table(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, "ATTENTION", tmp_path / "missing.csv")
    monkeypatch.setattr(ds, "ATTENTION_RECENT", tmp_path / "missing_recent.csv")
    assert ds.attention_wide().empty
    assert ds._attention_updated() is None


def test_missing_numbers_are_written_as_null_so_browsers_can_parse_them(tables, monkeypatch, tmp_path):
    import json

    from src.reddit import dashboard_export as de
    assert ds.to_json({"spark": [1.0, float("nan"), float("inf")], "n": 2}) == '{"spark": [1.0, null, null], "n": 2}'
    de._write(tmp_path / "now.json", {"prod": [float("nan")]})
    text = (tmp_path / "now.json").read_text()
    assert "NaN" not in text and json.loads(text) == {"prod": [None]}
