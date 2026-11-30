"""Synthetic scope integration. No market data, historical runs, or implicit capital."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.india_n6 import N6Runner
from src.india_week3_portfolio import AccountingPolicy, validate_panel
from src.india_week3_runner import TrialLedger
from src.india_week3_wiki_strategies import prepare_wiki_snapshots

_CONFIG = Path("india_research/submission/n6_20261130/evaluation_config.json")


@pytest.fixture
def runner():
    return N6Runner(_CONFIG)


def test_rejects_changed_config_and_keeps_old_cutoff(runner, tmp_path):
    assert len(runner.symbols) == len(set(runner.symbols)) == 100
    tampered = tmp_path / "config.json"
    tampered.write_bytes(_CONFIG.read_bytes().replace(b"2026-10-31", b"2027-10-31"))
    with pytest.raises(ValueError, match="frozen N6"):
        N6Runner(tampered)
    index = pd.DatetimeIndex(["2026-10-30T10:00Z"])
    panel = pd.DataFrame({"RELIANCE.NS": [100.0]}, index=index)
    with pytest.raises(ValueError, match="Holdout timestamp"):
        validate_panel(panel, panel, "test")


@pytest.fixture
def inputs(runner):
    vibe = os.getenv("VIBE_N6_ROOT")
    if not vibe:
        pytest.skip("Set VIBE_N6_ROOT to the pinned B3 Vibe checkout")
    calendar = runner.session_closes(
        Path(vibe), "2025-12-01", "2026-11-02", **_python()
    )
    index = calendar
    index = index[index < pd.Timestamp("2026-11-01", tz="UTC")]
    series = pd.Series(100 + np.arange(len(index)) / 2, index=index)
    frame = pd.DataFrame(
        {
            "high": series + 0.5,
            "low": series - 0.5,
            "close": series,
            "volume": 1000.0,
            "published_at": index,
        }
    )
    decision = pd.Timestamp("2026-10-20T00:00Z")
    wiki = pd.DataFrame(
        {
            "ticker": runner.symbols,
            "decision_at": decision,
            "attention_week": decision - pd.Timedelta(days=8),
            "wiki_published_at_guide": decision - pd.Timedelta(hours=12),
            "wiki_ratio": 1.0,
            "wiki_rz": 2.0,
            "eligible_at_snapshot": [True] * 80 + [False] * 20,
        }
    )
    return calendar, frame, wiki, decision


def test_real_b3_calendar_costs_scope_and_causal_usd_marks(runner, inputs, monkeypatch):
    vibe = os.getenv("VIBE_N6_ROOT")
    if not vibe:
        pytest.skip("Set VIBE_N6_ROOT to the pinned B3 Vibe checkout")
    calendar, frame, wiki, decision = inputs
    bars = {symbol: frame for symbol in runner.symbols}
    snapshots, features = runner.prepare(bars, frame, wiki, calendar=calendar)
    assert snapshots[decision][0].wiki_valid.sum() == 80
    with pytest.raises(ValueError, match="Exact frozen market basket"):
        prepare_wiki_snapshots("IN", bars, frame, wiki)
    close = pd.DataFrame({symbol: frame.close for symbol in runner.symbols}).loc[
        "2026-10-19":"2026-10-30"
    ]
    volume = pd.DataFrame(1000.0, index=close.index, columns=close.columns)
    policy = AccountingPolicy(100_000, "whole", "pretrade_nav_fee_inclusive_budget")
    with runner.cost_engine(Path(vibe), **_python()) as engine:
        args = {
            "close": close,
            "volume": volume,
            "daily_features": features,
            "policy": policy,
            "ledger": TrialLedger(),
            "provenance": {"mode": "synthetic"},
            "india_engine": engine,
        }
        extra = close.index.append(pd.DatetimeIndex(["2026-11-02T10:00Z"]))
        with pytest.raises(ValueError, match="Holdout timestamp"):
            runner.build(
                split="test",
                calendar=calendar,
                trial_id="out-of-scope",
                snapshots=snapshots,
                **{
                    **args,
                    "close": close.reindex(extra),
                    "volume": volume.reindex(extra),
                },
            )
        run = runner.build(
            split="test",
            calendar=calendar,
            trial_id="synthetic",
            snapshots=snapshots,
            **args,
        )
        assert run["plans"][decision].multiplier == 0.5
        assert len(run["result"].trades) == 2
        assert run["result"].daily.index[-1].date().isoformat() == "2026-10-30"
        assert (run["result"].fills["commission"] > 0).all()
        assert run["settings"]["n6_config_sha256"]
        below = wiki.copy()
        below.loc[79, "eligible_at_snapshot"] = False
        insufficient, _ = runner.prepare(bars, frame, below, calendar=calendar)
        cash = runner.build(
            split="test",
            calendar=calendar,
            trial_id="cash",
            snapshots=insufficient,
            **args,
        )
        assert cash["plans"][decision].status == "attention_unavailable"
        assert cash["result"].trades.empty

        # Validate the shared IC labels and random replay through the extended
        # scope while keeping this two-trade fixture deterministic.
        import src.india_week3_research as research

        monkeypatch.setattr(
            research,
            "original_rank_ic",
            lambda scores, labels, **kwargs: {
                "source_sha256": "fixture",
                "defined_intervals": 0,
            },
        )
        entries = {
            row.trade_id: close.index.get_loc(row.entry)
            for row in run["result"].trades.itertuples()
        }
        report = runner.evaluate(
            run,
            split="test",
            benchmark=frame.close.loc[close.index],
            close=close,
            volume=volume,
            snapshots=snapshots,
            policy=policy,
            ledger=args["ledger"],
            trial_prefix="controls",
            vibe_root=Path(vibe),
            india_engine=engine,
            random_candidates={k: [v] for k, v in entries.items()},
            max_attempts=1,
        )
        assert len(report["random"]) == 200

    rates = pd.Series(
        [80.0, 100.0],
        index=[
            close.index[0] - pd.Timedelta(hours=1),
            close.index[0] + pd.Timedelta(hours=1),
        ],
    )
    equity = run["result"].daily.nav
    usd, benchmark_usd = runner.usd_values(
        equity, frame.close.loc[close.index], rates, vibe_root=Path(vibe), **_python()
    )
    assert usd.iloc[0] == equity.iloc[0] / 80
    assert usd.iloc[1] == equity.iloc[1] / 100
    assert benchmark_usd.iloc[0] == frame.close.loc[close.index[0]] / 80
    with pytest.raises(ValueError, match="Holdout timestamp"):
        validate_panel(close, volume, "test")


def _python():
    executable = os.getenv("VIBE_N6_PYTHON")
    return {"python_executable": executable} if executable else {}


def test_holiday_close_is_rejected(runner, inputs):
    calendar, frame, wiki, _ = inputs
    holiday_index = pd.DatetimeIndex(["2026-10-20T10:00Z"])
    with pytest.raises(ValueError, match="reviewed NSE close"):
        runner.prepare(
            {}, frame.iloc[:1].set_axis(holiday_index), wiki, calendar=calendar
        )
