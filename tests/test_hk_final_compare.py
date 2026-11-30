"""Final B4/B5 contract with real hand-checked HK decay and missing markets."""

import json

import pytest

from src.hk_final.compare import attach_hk, build_report, load_b4


def item(market, ic):
    return {
        "market": market,
        "status": "ok",
        "factors": [
            {
                "name": "f",
                "ic_mean": ic,
                "ic_ir": ic * 10,
                "ls_sharpe_local": 0.6,
                "ls_sharpe_usd": 0.5,
            }
        ],
    }


def test_hk_columns_and_hand_computed_decay():
    result = build_report(
        {"run_id": "fixture", "universes": [item("us", 0.04), item("hk", 0.01)]}
    )
    row = result["factors"][0]
    assert row["hk"]["ic_mean"] == 0.01
    assert row["decay_vs_us"]["hk"] == 0.25
    assert row["decay_metrics_vs_us"]["hk"]["ls_sharpe_usd"] == 1
    assert row["deflated_sharpe"]["hk"] is None


def test_hk_only_has_values_but_no_us_denominator():
    row = build_report({"universes": [item("hk", 0.02)]})["factors"][0]
    assert row["hk"]["ic_ir"] == 0.2
    assert row["us"] is None and row["decay_vs_us"]["hk"] is None


def test_missing_hk_is_null_and_india_untouched():
    row = build_report({"universes": [item("us", 0.04), item("in", 0.02)]})["factors"][
        0
    ]
    assert row["hk"] is None and row["deflated_sharpe"]["hk"] is None
    assert row["in"]["ic_mean"] == 0.02 and row["decay_vs_us"]["in"] == 0.5


def test_zero_us_and_failed_hk_are_null():
    report = build_report(
        {
            "universes": [
                item("us", 0),
                {"market": "hk", "status": "error", "error": "missing source"},
            ]
        }
    )
    assert report["factors"][0]["decay_vs_us"]["hk"] is None
    assert report["market_status"]["hk"]["status"] == "error"


def test_duplicate_and_nonfinite_rejected():
    with pytest.raises(ValueError, match="one entry"):
        build_report({"universes": [item("hk", 0.01), item("hk", 0.02)]})
    with pytest.raises(ValueError, match="finite"):
        build_report({"universes": [item("hk", float("nan"))]})


def test_actual_team_index_preserves_ic_and_missing_portfolio_sharpe(tmp_path):
    envelope = {
        "status": "ok",
        "universe": "hsi",
        "period": "2020-2025",
        "zoo": "alpha101",
        "n_alphas_tested": 100,
        "top": [{"id": "alpha101_012", "ic_mean": 0.03, "ir": 0.2}],
        "horizon": 1,
        "forward_return_sampling": "daily",
    }
    (tmp_path / "hsi.json").write_text(json.dumps(envelope))
    index = {
        "schema_version": 1,
        "period": "2020-2025",
        "zoo": "alpha101",
        "universes": {
            "hsi": {"status": "ok", "path": "hsi.json"},
            "nifty100": {
                "status": "error",
                "error": "fixture unavailable",
                "path": None,
            },
        },
    }
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index))
    report = build_report(load_b4(path))
    assert report["factors"][0]["hk"]["ic_ir"] == 0.2
    assert report["factors"][0]["hk"]["ls_sharpe_local"] is None
    assert report["market_status"]["hk"]["coverage"]["possibly_truncated"] is True
    assert report["market_status"]["in"]["status"] == "error"


def test_team_index_rejects_path_escape_before_reading(tmp_path):
    path = tmp_path / "index.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "universes": {"hsi": {"status": "ok", "path": "../private.json"}},
            }
        )
    )
    with pytest.raises(ValueError, match="within"):
        load_b4(path)


def test_attach_hk_preserves_jamals_scaffold_and_recomputes_decay():
    existing = {
        "run_id": "team",
        "markets": ["us", "in"],
        "factors": [
            {
                "name": "f",
                "us": {"ic_mean": 0.04},
                "in": {"ic_mean": 0.03, "custom": "preserved"},
                "decay_vs_us": {"in": 0.75},
                "deflated_sharpe": {"in": 0.6},
                "team_note": "keep",
            }
        ],
    }
    result = attach_hk(existing, build_report({"universes": [item("hk", 0.01)]}))
    row = result["factors"][0]
    assert row["in"] == existing["factors"][0]["in"]
    assert row["team_note"] == "keep" and row["deflated_sharpe"]["in"] == 0.6
    assert row["decay_vs_us"] == {"in": 0.75, "hk": 0.25}
    assert "hk" not in existing["factors"][0]
