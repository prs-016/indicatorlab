"""Register then execute the user-authorized five-strategy HK study once."""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, skew

from src.hk_final.compare import build_report, markdown, upstream_statistics
from src.hk_final.features import (
    DESCRIPTIONS,
    STRATEGIES,
    digest,
    load_panel,
    schedules,
)
from src.hk_final.simulation import metrics, rank_ic, simulate

TRAIN = ("2016-06-01", "2021-12-31")
TEST = ("2022-01-01", "2026-10-31")


def write(path: Path, value: dict) -> None:
    """Write strict JSON, rejecting accidental NaN/Infinity metrics."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def register(source: Path, output: Path, agent: Path) -> dict:
    """Freeze rules and input/code digests before any empirical model calculation."""
    output.mkdir(parents=True, exist_ok=False)
    panel = load_panel(source)
    code = Path(__file__).parent
    protocol = {
        "source_code_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "registered_at": datetime.now(UTC).isoformat(),
        "status": "registered_before_evaluation",
        "authorization": "User requested five advanced non-momentum strategies on 2026-11-29; not a verified November 22 team selection",
        "train": TRAIN,
        "test": TEST,
        "holdout_start": "2026-11-01",
        "universe_count": len(panel.codes),
        "universe": "Dated 95-name operational HSI roster; retrospective membership, IPO availability retained",
        "strategies": DESCRIPTIONS,
        "variants": "None; five fixed hypotheses, no parameter search",
        "signal_lookback_sessions": 126,
        "execution": "Weekly first native session open, strictly prior information; 95% budget; 10% name cap; long-only",
        "selection": "Highest TRAIN net HKD Sharpe among the five, lexical tie-break; nominee may still DROP. Freeze before TEST.",
        "ablations": {
            "primary": "PCA to one common component; covariance to diagonal; downside risk to total volatility; omit spread; omit gap beta, respectively",
            "equal_weight": "Same selected stocks but equal weights, still 10% capped",
        },
        "random_controls": 200,
        "random_seed": 20261129,
        "costs": {
            "slippage_per_side": 0.001,
            "commission": 0.00015,
            "levy": 0.0000565,
            "settlement": 0.00002,
            "duty": "ceil(HKD notional * 0.0013 from 2021-08-01 through 2023-11-16; 0.001 otherwise), both sides",
        },
        "fees_limit": "Other charges retain the existing Vibe model; broker-specific extras and personal taxes are not certified all-in costs",
        "fx": "HKD per USD, divide local equity; date close conservatively usable next UTC midnight, forward only; availability is an explicit research assumption",
        "prior_recorded_invocations": 354,
        "dsr_policy": "Upstream DSR; 354 known prior invocations plus all 15 new base/ablation hypotheses; trial dispersion from 15 train paths. Approximate because complete prior trial returns are not available.",
        "keep_rule": "TRAIN Sharpe>0, TEST Sharpe>HSI, TEST random percentile>=90, approximate DSR>=0.95, TEST drawdown>-0.30. Otherwise DROP. IC is diagnostic, especially for risk-only models.",
        "research_limits": [
            "Historical membership and board lots are not point-in-time",
            "Older 2022-2025 history was already observed in prior studies; this is exploratory, not a new untouched holdout",
            "Yahoo histories are retrieval-time adjusted vintages; feature adjusted-close returns and nominal split-adjusted execution/dividend accounting differ from as-traded historical share units",
            "No HK Reddit, Wikipedia or LLM scores are invented; these five signals use saved OHLCV only",
        ],
        "method_sources": [
            "https://math.nyu.edu/~avellane/AvellanedaLeeStatArb20090616.pdf",
            "https://ledoit.net/honey.pdf",
            "https://doi.org/10.1111/j.1540-6261.2012.01729.x",
        ],
        "source_hashes": {p.name: digest(p) for p in sorted(code.glob("*.py"))},
        "upstream_statistics_sha256": digest(agent / "src/quantlib/multipletesting.py"),
        "inputs": panel.manifest,
    }
    write(output / "registration.json", protocol)
    return protocol


def plot_outputs(
    output: Path, frame: pd.DataFrame, results: list[dict], controls: pd.DataFrame
) -> None:
    """Create standalone equity and baseline figures from actual computed values."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with plt.rc_context(
        {"figure.figsize": (11, 6), "axes.grid": True, "grid.alpha": 0.2}
    ):
        fig, ax = plt.subplots()
        for name in STRATEGIES:
            ax.plot(
                pd.to_datetime(frame.date),
                frame[name] / frame[name].iloc[0],
                label=name.replace("_", " "),
                linewidth=1,
            )
        ax.plot(
            pd.to_datetime(frame.date),
            frame.benchmark_hkd / frame.benchmark_hkd.iloc[0],
            color="black",
            label="HSI price index",
            linewidth=1.5,
        )
        ax.set(
            title="Exploratory HK test: 2022 to October 2026",
            ylabel="Equity (first plotted close = 1)",
        )
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(output / "equity_curve.png", dpi=160)
        plt.close(fig)
        fig, axes = plt.subplots(2, 3, figsize=(12, 7))
        for ax, row in zip(axes.flat, results):
            values = controls[
                (controls.strategy == row["strategy"]) & (controls.split == "test")
            ].sharpe
            ax.hist(values.dropna(), bins=20, color="#7198b8")
            ax.axvline(row["sharpe"], color="#b42f38", linewidth=2)
            ax.set(
                title=row["strategy"].replace("_", " "), xlabel="Annualized net Sharpe"
            )
        axes.flat[-1].axis("off")
        fig.suptitle("200 random stock-selection controls per strategy; red = actual")
        fig.tight_layout()
        fig.savefig(output / "random_baseline.png", dpi=160)
        plt.close(fig)


def run(source: Path, output: Path, agent: Path) -> dict:
    """Run all frozen train cases, freeze nominee, then evaluate TEST once."""
    protocol = json.loads((output / "registration.json").read_text())
    if (output / "execution_started.json").exists():
        raise ValueError(
            "This registration has already started; inspect saved state rather than rerunning TEST"
        )
    for name, expected in protocol["source_hashes"].items():
        if digest(Path(__file__).parent / name) != expected:
            raise ValueError("Registered source changed before evaluation")
    panel = load_panel(source)
    if panel.manifest != protocol["inputs"]:
        raise ValueError("Registered inputs changed")
    if (
        digest(agent / "src/quantlib/multipletesting.py")
        != protocol["upstream_statistics_sha256"]
    ):
        raise ValueError("Registered upstream statistics changed")
    write(
        output / "execution_started.json",
        {
            "started_at": datetime.now(UTC).isoformat(),
            "registration_sha256": digest(output / "registration.json"),
        },
    )
    plans, evaluations, controls, ablations = {}, {}, [], []
    for strategy in STRATEGIES:
        for variant in (None, "primary", "equal_weight"):
            key = strategy + ("__" + variant if variant else "")
            plans[key] = schedules(panel, strategy, variant)
            evaluations[key] = {"train": simulate(panel, plans[key], *TRAIN)}
            print(
                json.dumps(
                    {
                        "stage": "train",
                        "strategy": key,
                        "sharpe": evaluations[key]["train"]["metrics"]["sharpe"],
                    }
                ),
                flush=True,
            )
    ranked = sorted(
        STRATEGIES,
        key=lambda key: (
            -(evaluations[key]["train"]["metrics"]["sharpe"] or -1e6),
            key,
        ),
    )
    nominee = ranked[0]
    write(
        output / "train_selection.json",
        {
            "selected_at": datetime.now(UTC).isoformat(),
            "strategy": nominee,
            "ranked_train": [
                {"strategy": s, **evaluations[s]["train"]["metrics"]} for s in ranked
            ],
            "rule": protocol["selection"],
            "selection_before_test": True,
        },
    )
    trial_sharpes = [
        float(r["train"]["returns"].mean() / r["train"]["returns"].std(ddof=1))
        for r in evaluations.values()
    ]
    module = upstream_statistics(agent)
    results, frame = [], None
    for number, strategy in enumerate(STRATEGIES):
        base = evaluations[strategy]
        base["test"] = simulate(panel, plans[strategy], *TEST)
        test = base["test"]
        if frame is None:
            positions = test["positions"]
            benchmark = panel.benchmark.iloc[positions].to_numpy(float)
            previous = float(panel.benchmark.iloc[positions[0] - 1])
            benchmark_curve = 7_800_000 * benchmark / previous
            benchmark_metrics = metrics(benchmark_curve, 7_800_000)
            frame = pd.DataFrame(
                {
                    "date": panel.dates[positions].strftime("%Y-%m-%d"),
                    "benchmark_hkd": benchmark_curve,
                }
            )
        frame[strategy] = test["equity"]
        frame[strategy + "__usd"] = test["equity_usd"]
        print(
            json.dumps(
                {
                    "stage": "test_once",
                    "strategy": strategy,
                    "sharpe": test["metrics"]["sharpe"],
                }
            ),
            flush=True,
        )
        for split, dates in (("train", TRAIN), ("test", TEST)):
            for run_id in range(protocol["random_controls"]):
                seed = (
                    protocol["random_seed"]
                    + number * 10000
                    + (5000 if split == "test" else 0)
                    + run_id
                )
                control = simulate(panel, plans[strategy], *dates, seed=seed)
                controls.append(
                    {
                        "strategy": strategy,
                        "split": split,
                        "run": run_id,
                        "seed": seed,
                        "sharpe": control["metrics"]["sharpe"],
                    }
                )
            print(
                json.dumps(
                    {
                        "stage": "random_complete",
                        "strategy": strategy,
                        "split": split,
                        "runs": 200,
                    }
                ),
                flush=True,
            )
        for variant in ("primary", "equal_weight"):
            key = strategy + "__" + variant
            evaluations[key]["test"] = simulate(panel, plans[key], *TEST)
            for split in ("train", "test"):
                ablations.append(
                    {
                        "strategy": strategy,
                        "ablation": variant,
                        "split": split,
                        **evaluations[key][split]["metrics"],
                    }
                )
        returns = test["returns"]
        dsr = module.deflated_sharpe_ratio(
            float(returns.mean() / returns.std(ddof=1)),
            n_trials=protocol["prior_recorded_invocations"] + len(plans),
            n_observations=len(returns),
            trial_sharpe_std=float(np.std(trial_sharpes, ddof=1)),
            skew=float(skew(returns, bias=False)),
            kurtosis=float(kurtosis(returns, fisher=False, bias=False)),
        )
        percentile = float(
            np.mean(
                [
                    v["sharpe"] <= test["metrics"]["sharpe"]
                    for v in controls
                    if v["strategy"] == strategy and v["split"] == "test"
                ]
            )
            * 100
        )
        keep = (
            base["train"]["metrics"]["sharpe"] > 0
            and test["metrics"]["sharpe"] > benchmark_metrics["sharpe"]
            and percentile >= 90
            and dsr.deflated_sharpe_ratio >= 0.95
            and test["metrics"]["max_drawdown"] > -0.30
        )
        row = {
            "strategy": strategy,
            "what_it_does": DESCRIPTIONS[strategy],
            **rank_ic(panel, plans[strategy], *TEST),
            **test["metrics"],
            "sharpe_usd": test["usd_metrics"]["sharpe"],
            "train_sharpe": base["train"]["metrics"]["sharpe"],
            "random_baseline_percentile": percentile,
            "deflated_sharpe": asdict(dsr),
            "dsr_calibration": "approximate; historical trial dispersion incomplete",
            "benchmark_sharpe": benchmark_metrics["sharpe"],
            "decision": "KEEP" if keep else "DROP",
            "fees_hkd": test["total_fees_hkd"],
            "orders": test["orders"],
        }
        failed = []
        if row["train_sharpe"] <= 0:
            failed.append("negative training Sharpe")
        if row["sharpe"] <= row["benchmark_sharpe"]:
            failed.append("did not beat HSI risk-adjusted return")
        if percentile < 90:
            failed.append("below the 90th random-control percentile")
        if dsr.deflated_sharpe_ratio < 0.95:
            failed.append("did not clear the exploratory search correction")
        if row["max_drawdown"] <= -0.30:
            failed.append("drawdown exceeded 30 percent")
        row["why"] = (
            "; ".join(failed)
            if failed
            else "Cleared the frozen study gates; retain for further out-of-sample research, not live-trading approval"
        )
        results.append(row)
        write(output / (strategy + ".json"), row)
        np.savez_compressed(
            output / (strategy + "_native_input.npz"),
            dates=panel.dates.values,
            codes=np.array(panel.codes),
            lots=panel.lots,
            open=panel.fields["open"].to_numpy(),
            close=panel.fields["close"].to_numpy(),
            volume=panel.fields["volume"].to_numpy(),
            dividend=panel.fields["dividend"].fillna(0).to_numpy(),
            fx=panel.fx.to_numpy(),
            decision_positions=plans[strategy]["positions"],
            weights=plans[strategy]["weights"],
        )
    pd.DataFrame(controls).to_csv(output / "random_baseline.csv", index=False)
    pd.DataFrame(ablations).to_csv(output / "ablation.csv", index=False)
    frame.to_csv(output / "equity_curve.csv", index=False)
    chosen = next(r for r in results if r["strategy"] == nominee)
    report = {
        "status": "completed_exploratory",
        "market": "hk",
        "strategy": nominee,
        "team_final_strategy_confirmed": False,
        "train": TRAIN,
        "test": TEST,
        **chosen,
        "strategies": results,
        "universe_count": len(panel.codes),
        "registration_sha256": digest(output / "registration.json"),
        "limits": protocol["research_limits"],
    }
    write(output / "metrics.json", report)
    b4 = {
        "run_id": "hk-five-non-momentum-20261129",
        "universes": [
            {
                "universe": "hsi",
                "market": "hk",
                "currency": "HKD",
                "start": TEST[0],
                "end": TEST[1],
                "status": "ok",
                "n_assets": len(panel.codes),
                "factors": [
                    {
                        "name": r["strategy"],
                        "ic_mean": r["ic_mean"],
                        "ic_ir": r["ic_ir"],
                        "ls_sharpe_local": None,
                        "ls_sharpe_usd": None,
                        "long_only_sharpe_local": r["sharpe"],
                        "long_only_sharpe_usd": r["sharpe_usd"],
                        "n_periods": r["n_periods"],
                    }
                    for r in results
                ],
            }
        ],
    }
    write(output / "b4_hk_long_only.json", b4)
    # Long-only study Sharpes cannot be relabelled long-short B5 Sharpes.
    comparison = build_report(b4)
    write(output / "b5_report.json", comparison)
    (output / "b5_report.md").write_text(markdown(comparison))
    plot_outputs(output, frame, results, pd.DataFrame(controls))
    print(
        json.dumps(
            {"stage": "complete", "nominee": nominee, "decision": chosen["decision"]}
        ),
        flush=True,
    )
    return report


def main() -> None:
    """Register or execute one immutable final-week study from explicit paths."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["register", "run"])
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--vibe-agent", type=Path, required=True)
    args = parser.parse_args()
    (register if args.action == "register" else run)(
        args.source, args.output, args.vibe_agent
    )


if __name__ == "__main__":
    main()
