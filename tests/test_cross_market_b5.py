"""Small synthetic inputs exercise the dashboard and report contracts."""

import json
import os
import sys
from pathlib import Path

import pytest

from src.cross_market_b5 import dashboard_json, main
from src.hk_final.compare import build_report


@pytest.fixture
def b4():
    metrics = {
        "us": (0.08, 0.4, 2.0, 2.0),
        "in": (0.02, 0.2, 1.5, 1.0),
        "hk": (-0.04, -0.1, 0.5, 0.25),
    }
    keys = ("ic_mean", "ic_ir", "ls_sharpe_local", "ls_sharpe_usd")
    return {
        "run_id": "synthetic-test",
        "universes": [
            {
                "market": market,
                "status": "ok",
                "factors": [{"name": "factor-a", **dict(zip(keys, values))}],
            }
            for market, values in metrics.items()
        ],
    }


def test_cli_emits_exact_guide_schema_and_all_metric_ratios(tmp_path, monkeypatch, b4):
    source, out, summary = (tmp_path / name for name in ("b4.json", "b5.json", "b5.md"))
    source.write_text(json.dumps(b4))
    monkeypatch.setattr(
        sys,
        "argv",
        ["b5", str(source), "--json", str(out), "--markdown", str(summary)],
    )
    main()
    payload = json.loads(out.read_text())
    assert payload == {
        "run_id": "synthetic-test",
        "markets": ["us", "in", "hk"],
        "factors": [
            {
                "name": "factor-a",
                **{
                    item["market"]: {
                        key: value
                        for key, value in item["factors"][0].items()
                        if key != "name"
                    }
                    for item in b4["universes"]
                },
                "decay_vs_us": {"in": 0.25, "hk": -0.5},
                "deflated_sharpe": {"us": None, "in": None, "hk": None},
            }
        ],
    }
    rendered = summary.read_text()
    assert (
        "| factor-a | IN | 0.02 | 0.2 | 1.5 | 1 | 0.25 | 0.5 | 0.75 | 0.5 | — |"
        in rendered
    )
    assert (
        "| factor-a | HK | -0.04 | -0.1 | 0.5 | 0.25 | -0.5 | -0.25 | 0.25 | 0.125 | — |"
        in rendered
    )
    with pytest.raises(SystemExit):
        main()


def test_missing_markets_and_zero_us_denominator_are_null(b4):
    b4["universes"].pop(1)
    b4["universes"][0]["factors"][0]["ic_mean"] = 0
    row = dashboard_json(build_report(b4))["factors"][0]
    assert row["in"] is None
    assert row["decay_vs_us"] == {"in": None, "hk": None}
    assert row["deflated_sharpe"]["in"] is None


def test_real_vibe_dsr_consumes_full_trial_ledger(b4):
    agent_dir = os.environ.get("VIBE_AGENT_DIR")
    if not agent_dir:
        pytest.skip("Set VIBE_AGENT_DIR to run against the upstream DSR implementation")
    returns = [-0.012, 0.016, 0.006, -0.003, 0.02, -0.002] * 5
    for item in b4["universes"]:
        item["factors"][0]["net_daily_returns_usd"] = returns
    ledger = {
        "complete": True,
        "return_frequency": "daily",
        "n_trials": 6,
        "per_observation_sharpes": [-0.5, -0.25, 0.0, 0.1, 0.25, 0.5],
    }
    agent = Path(agent_dir)
    row = dashboard_json(build_report(b4, agent=agent, trial_ledger=ledger))["factors"][
        0
    ]
    dsr = row["deflated_sharpe"]
    assert dsr["us"] == dsr["in"] == dsr["hk"]
    assert 0 < dsr["in"] < 1

    fewer_trials = {
        **ledger,
        "n_trials": 2,
        "per_observation_sharpes": [-0.25, 0.25],
    }
    fewer = build_report(b4, agent=agent, trial_ledger=fewer_trials)["factors"][0]
    assert fewer["deflated_sharpe"]["in"] > dsr["in"]
    partial = build_report(b4, agent=agent, trial_ledger={**ledger, "complete": False})
    assert partial["factors"][0]["deflated_sharpe"] == dict.fromkeys(("us", "in", "hk"))
