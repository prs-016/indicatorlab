"""Publish only derived final-week research summaries, never private price arrays."""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, skew

from src.hk_final.compare import upstream_statistics
from src.hk_final.features import digest

LABELS = {
    "pca_residual_reversion": "PCA residual reversal",
    "shrinkage_minimum_variance": "Shrinkage minimum variance",
    "downside_risk_balance": "Downside-risk balance",
    "liquidity_quality": "Liquidity quality",
    "overnight_gap_reversion": "Overnight-gap reversal",
}
EXPLANATIONS = {
    "pca_residual_reversion": "The rank signal was nearly zero, while frequent basket changes incurred HK costs. Removing PCA did better in training, so extra model complexity did not establish an edge.",
    "shrinkage_minimum_variance": "Risk reduction performed well versus random stock selection. However, equal-weighting did better in training and the result did not clear the conservative search correction. A risk allocator is not automatically a return-prediction alpha.",
    "downside_risk_balance": "Defensive exposure gave the strongest risk-adjusted result and beat the random controls. The downside-versus-total-volatility ablation added little in training, and statistical evidence still fell below the frozen confidence gate.",
    "liquidity_quality": "Liquid defensive stocks outperformed random selection, but losses were still too deep for the drawdown gate. Removing the spread proxy improved training Sharpe, so its extra signal was not clearly useful.",
    "overnight_gap_reversion": "The small positive rank correlation did not become profitable net portfolio returns. Repeated reallocation, costs and negative information continuing after gaps are plausible explanations; these are hypotheses, not proven causal attribution.",
}


def strict_json(path: Path, value) -> None:
    """Write portable, finite JSON to an explicitly prepared result directory."""
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def package(
    study: Path, native: Path, calendar: Path, cross: Path, agent: Path, root: Path
) -> None:
    """Export derived canonical outputs and a slide-ready report without reruns."""
    destination = root / "results/final/hk"
    destination.mkdir(parents=True, exist_ok=False)
    originals = [
        "registration.json",
        "train_selection.json",
        "ablation.csv",
        "random_baseline.csv",
        "equity_curve.png",
        "random_baseline.png",
    ]
    for name in originals:
        shutil.copy2(study / name, destination / name)
    original = json.loads((study / "metrics.json").read_text())
    confirmations = json.loads((native / "native_confirmation.json").read_text())
    supplemental = json.loads(calendar.read_text())
    if not supplemental["nominee_unchanged"] or any(
        not r["within_point_one"] for r in confirmations
    ):
        raise ValueError(
            "Final reporting requires unchanged nominee and successful native confirmation"
        )
    strict_json(destination / "original_study_metrics.json", original)
    strict_json(destination / "native_confirmation.json", confirmations)
    strict_json(destination / "training_calendar_supplement.json", supplemental)
    frame = pd.read_csv(study / "equity_curve.csv")
    nominee = original["strategy"]
    frame["equity_hkd"] = frame[nominee]
    frame["equity_usd"] = frame[nominee + "__usd"]
    frame["equity"] = frame[nominee]
    frame["benchmark"] = frame["benchmark_hkd"]
    frame.to_csv(destination / "equity_curve.csv", index=False)
    module = upstream_statistics(agent)
    trained = {r["strategy"]: r for r in supplemental["train_only_results"]}
    trial_sharpes = supplemental["corrected_train_per_observation_sharpes"]
    # Deliberately conservative invocation count. Historical trial dispersion
    # remains incomplete, so this is labelled exploratory rather than certified.
    n_trials = 354 + 15 + 15 + 5 + 2
    results = original["strategies"]
    for row in results:
        values = frame[row["strategy"]].to_numpy()
        returns = values / np.r_[7_800_000, values[:-1]] - 1
        adjusted = module.deflated_sharpe_ratio(
            float(returns.mean() / returns.std(ddof=1)),
            n_trials=n_trials,
            n_observations=len(returns),
            trial_sharpe_std=float(np.std(trial_sharpes, ddof=1)),
            skew=float(skew(returns, bias=False)),
            kurtosis=float(kurtosis(returns, fisher=False, bias=False)),
        )
        row["original_deflated_sharpe"] = row["deflated_sharpe"]
        row["deflated_sharpe"] = asdict(adjusted)
        row["corrected_train_sharpe"] = trained[row["strategy"]]["sharpe"]
        row["interpretation"] = EXPLANATIONS[row["strategy"]]
        row["turnover_annualized"] = row["turnover"] / (row["n_periods"] / 252)
        row["native_confirmation"] = next(
            c for c in confirmations if c["strategy"] == row["strategy"]
        )
        # Results were DROP under the frozen gate already. More conservative
        # post-validation accounting must never upgrade an observed result.
        if row["decision"] != "DROP":
            raise ValueError(
                "Review any changed decision rather than automatically upgrading it"
            )
        strict_json(destination / (row["strategy"] + ".json"), row)
    chosen = next(row for row in results if row["strategy"] == nominee)
    report = {
        **original,
        **chosen,
        "strategies": results,
        "currency": "HKD",
        "native_confirmed": True,
        "turnover_definition": "cumulative gross traded notional/pre-trade equity; annualized also supplied",
        "ic_definition": "mean weekly cross-sectional Spearman(score, next rebalance open-to-open cash total return)",
        "post_validation_dsr": {
            "n_trials": n_trials,
            "terms": {
                "known_prior": 354,
                "original_hypotheses": 15,
                "train_calendar_rechecks": 15,
                "native_confirmations": 5,
                "three_market_samples": 2,
            },
            "dispersion": "15 corrected TRAIN per-observation Sharpes; complete historical trial dispersion unavailable",
            "calibration": "exploratory, approximate",
        },
        "data_quality_supplement": "Three empty pre-2022 HSI closure rows removed for TRAIN-only audit; nominee unchanged and every TEST target identical. No TEST portfolio rerun.",
        "native_validation_correction": "First native attempt stopped during input construction before any portfolio ran. Eager array loading, the documented 2023-10-09 late open and a weekly-budget accounting regression were corrected; frozen HK strategy schedules and original TEST equities were not changed.",
    }
    strict_json(destination / "metrics.json", report)
    rows = [
        {
            "strategy": LABELS[r["strategy"]],
            "ic": r["ic_mean"],
            "sharpe_hkd": r["sharpe"],
            "sharpe_usd": r["sharpe_usd"],
            "random_percentile": r["random_baseline_percentile"],
            "deflated_sharpe": r["deflated_sharpe"]["deflated_sharpe_ratio"],
            "decision": r["decision"],
            "what_it_does": r["what_it_does"],
            "why": r["interpretation"],
        }
        for r in results
    ]
    pd.DataFrame(rows).to_csv(destination / "strategy_summary.csv", index=False)
    lines = [
        "# Five advanced HK strategies without momentum",
        "",
        "Train: 2016-06-01 to 2021-12-31. Test: 2022-01-01 to 2026-10-31. Dated 95-name roster; long-only, after modeled fees and board lots.",
        "",
        "This is the user's new exploratory study, not a verified November 22 team-final selection. Earlier test history was already observed; membership/lot assumptions and incomplete historical trial dispersion prevent a certified live-trading conclusion.",
        "",
        "| Strategy | IC | Sharpe HKD | Sharpe USD | Random percentile | Keep/drop |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['strategy']} | {row['ic']:.4f} | {row['sharpe_hkd']:.3f} | {row['sharpe_usd']:.3f} | {row['random_percentile']:.1f} | {row['decision']} |"
        )
    lines += [
        "",
        "IC is diagnostic for the risk-allocation models; it does not establish a market-neutral trading edge. There were 200 random stock-selection controls for each strategy/split (2,000 controls total) and two drop-one/allocation ablations per strategy. No parameters were selected on TEST.",
        "",
        "All five remain DROP under the frozen confidence/risk gates. This does not mean every strategy lost money. The positive risk portfolios fail the exploratory deflated-Sharpe threshold; liquidity quality also exceeds the drawdown limit.",
        "",
    ]
    for row in results:
        lines += [
            "## " + LABELS[row["strategy"]],
            "",
            row["what_it_does"],
            "",
            row["interpretation"],
            "",
            "Frozen gate outcome: " + row["why"] + ".",
            "",
        ]
    lines += [
        "## Verification and limitations",
        "",
        "All five native Vibe Sharpe differences are below 0.01 (the guide allows 0.1). The original source commit is "
        + json.loads((study / "registration.json").read_text())["source_code_commit"]
        + ". Source and input digests were registered before evaluation; the train nominee was saved before TEST.",
        "",
        "The calendar supplement removes three empty vendor rows on closed pre-2022 dates for a TRAIN-only recheck. Downside-risk balance remains the nominee, and all five TEST target paths match exactly. Original results are retained, not silently replaced. Post-validation DSR conservatively counts 391 known invocations but remains approximate because prior trial dispersion is incomplete.",
        "",
        "HKD-per-USD observations are used forward-only under an explicit next-UTC-day availability assumption. Current lots used historically and retrieval-time adjusted histories create additional limitations. Modeled fees exclude unverified broker extras and personal taxes.",
        "",
        "Method references: [Avellaneda and Lee](https://math.nyu.edu/~avellane/AvellanedaLeeStatArb20090616.pdf), [Ledoit and Wolf](https://ledoit.net/honey.pdf), [Corwin and Schultz](https://doi.org/10.1111/j.1540-6261.2012.01729.x). These are simplified long-only research variants, not exact replications or claims about any firm's proprietary strategies.",
        "",
    ]
    (destination / "REPORT.md").write_text("\n".join(lines))
    comparison = root / "results/cross_market"
    comparison.mkdir(parents=True, exist_ok=True)
    for name in ("b4_hk_long_only.json", "b5_report.json", "b5_report.md"):
        shutil.copy2(study / name, comparison / name)
    for folder, source_folder in (
        ("cross_market", "cross_market_v2"),
        ("b6_demo", "b6_demo_v2"),
    ):
        target = root / (
            "results/final/cross_market"
            if folder == "cross_market"
            else "results/cross_market/b6_demo"
        )
        target.mkdir(parents=True, exist_ok=False)
        for name in (
            "metrics.json",
            "equity_curve.csv",
            "equity_curve.png",
            "transfers.json",
        ):
            shutil.copy2(cross / source_folder / name, target / name)
    slide = root / "results/for_slides/jack.md"
    slide.parent.mkdir(parents=True, exist_ok=True)
    cross_report = json.loads(
        (root / "results/final/cross_market/metrics.json").read_text()
    )
    slide.write_text(
        "\n".join(lines[:13])
        + "\n\nFull details: [HK report](../final/hk/REPORT.md).\n\n"
        + f"The three-market test-period sample has USD Sharpe {cross_report['sharpe']:.3f}, using 40% US / 30% India / 30% HK with native costs and causal FX. It is provisional: 10 US / 10 India / 95 HK names, retrospective roster, adjustment-unit assumptions, and India's B3 session hook still require review. It is not the team-final or a full S&P 500/NIFTY 100 run.\n\n"
        + "[HK equity](../final/hk/equity_curve.png) · [random controls](../final/hk/random_baseline.png) · [cross-market equity](../final/cross_market/equity_curve.png).\n\n"
        + "Tencent's November 12 measurement: median last-trade age 10.63s, p95 86.58s; not a latency guarantee. No AWS deployment or broker order was performed.\n"
    )
    manifest = {
        str(path.relative_to(root)): digest(path)
        for directory in (destination, comparison, root / "results/final/cross_market")
        for path in directory.rglob("*")
        if path.is_file() and path.name != "publication_manifest.json"
    }
    manifest[str(slide.relative_to(root))] = digest(slide)
    strict_json(
        destination / "publication_manifest.json",
        {
            "contains_raw_prices": False,
            "contains_private_native_arrays": False,
            "files": manifest,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("study", "native", "calendar", "cross", "agent", "root"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    package(args.study, args.native, args.calendar, args.cross, args.agent, args.root)
