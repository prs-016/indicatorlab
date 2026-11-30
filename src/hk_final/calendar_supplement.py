"""Audit a pre-2022 calendar correction without rerunning any TEST portfolio."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from src.hk_final.features import STRATEGIES, load_panel, schedules
from src.hk_final.simulation import simulate


def supplement(source: Path, study: Path, output: Path) -> dict:
    """Recheck TRAIN only and prove the five frozen TEST target paths unchanged."""
    if output.exists():
        raise ValueError("Preserve the existing calendar supplement")
    panel = load_panel(source)
    old = json.loads((study / "train_selection.json").read_text())
    rows, trial_sharpes, equality = [], [], {}
    for strategy in STRATEGIES:
        for variant in (None, "primary", "equal_weight"):
            plan = schedules(panel, strategy, variant)
            key = strategy + ("__" + variant if variant else "")
            result = simulate(panel, plan, "2016-06-01", "2021-12-31")
            rows.append({"strategy": key, **result["metrics"]})
            returns = result["returns"]
            trial_sharpes.append(float(returns.mean() / returns.std(ddof=1)))
            if variant is None:
                with np.load(
                    study / (strategy + "_native_input.npz"), allow_pickle=False
                ) as data:
                    old_dates = np.asarray(data["dates"])[data["decision_positions"]]
                    old_weights = data["weights"]
                current_dates = panel.dates[plan["positions"]].to_numpy()
                previous = old_weights[old_dates >= np.datetime64("2022-01-01")]
                current = plan["weights"][current_dates >= np.datetime64("2022-01-01")]
                if not np.array_equal(
                    old_dates[old_dates >= np.datetime64("2022-01-01")],
                    current_dates[current_dates >= np.datetime64("2022-01-01")],
                ):
                    raise ValueError("The corrected TEST decision calendar changed")
                if not np.allclose(previous, current, rtol=0, atol=1e-12):
                    raise ValueError(
                        "TEST targets changed: do not rerun or silently replace results"
                    )
                equality[strategy] = {
                    "same_dates": True,
                    "max_weight_difference": float(np.max(np.abs(previous - current))),
                }
    base = [row for row in rows if "__" not in row["strategy"]]
    chosen = min(base, key=lambda row: (-row["sharpe"], row["strategy"]))["strategy"]
    report = {
        "created_at": datetime.now(UTC).isoformat(),
        "correction": "Exclude three empty pre-2022 HSI vendor placeholder rows on evidenced closed sessions from rolling trading-session lookbacks",
        "excluded_dates": panel.manifest["excluded_nontrading_benchmark_placeholders"],
        "test_portfolios_rerun": False,
        "test_target_verification": equality,
        "original_nominee": old["strategy"],
        "corrected_train_nominee": chosen,
        "nominee_unchanged": chosen == old["strategy"],
        "train_only_results": rows,
        "corrected_train_per_observation_sharpes": trial_sharpes,
        "limits": "Original preregistration/results are retained. This is a disclosed data-quality supplement after the first study; no TEST rule, target or equity was reoptimized or re-evaluated.",
    }
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(supplement(args.source, args.study, args.output)))
