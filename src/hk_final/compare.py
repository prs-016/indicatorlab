"""B5 HK columns using the final-week B4/B5 wire contract."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
from scipy.stats import kurtosis, skew

METRICS = ("ic_mean", "ic_ir", "ls_sharpe_local", "ls_sharpe_usd")
UNIVERSES = {"sp500": "us", "nifty100": "in", "hsi": "hk"}


def upstream_statistics(agent: Path):
    """Load the pinned upstream DSR implementation without mixing src packages."""
    source = agent / "src/quantlib/multipletesting.py"
    spec = importlib.util.spec_from_file_location("hk_final_upstream_stats", source)
    if spec is None or spec.loader is None:
        raise ValueError("Vibe multiple-testing module is unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def finite(value):
    """Validate a metric as a finite JSON number or preserve unavailable null."""
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError("Metric must be a finite number or null")
    return float(value)


def build_report(
    b4: dict, *, agent: Path | None = None, trial_ledger: dict | None = None
) -> dict:
    """Return B5 market blocks, null-safe HK decay and upstream deflated Sharpe.

    DSR needs actual daily USD net returns and an explicit complete trial ledger.
    Without them it stays null. No IC-to-Sharpe or annualisation inference occurs.
    decay_vs_us.hk is the IC-mean ratio; the companion mapping exposes all four
    metric ratios without changing the guide's scalar decay field.
    """
    factors, seen, states = {}, set(), {}
    for universe in b4.get("universes", []):
        market = universe.get("market") or UNIVERSES.get(universe.get("universe"))
        if market not in {"us", "in", "hk"} or market in states:
            raise ValueError("B4 needs at most one entry per supported market")
        states[market] = {
            "status": universe.get("status"),
            "error": universe.get("error"),
        }
        if universe.get("status") != "ok":
            continue
        for row in universe.get("factors", []):
            name = row.get("name")
            if not isinstance(name, str) or not name or (name, market) in seen:
                raise ValueError("Factor names must be nonempty and unique per market")
            seen.add((name, market))
            factors.setdefault(name, {})[market] = row
    ledger = trial_ledger or {}
    trials = np.asarray(ledger.get("per_observation_sharpes", []), dtype=float)
    usable = (
        agent is not None
        and ledger.get("complete") is True
        and ledger.get("return_frequency") == "daily"
        and ledger.get("n_trials") == len(trials)
        and len(trials) > 1
    )
    module = upstream_statistics(agent) if usable else None
    if usable and not np.isfinite(trials).all():
        raise ValueError("Trial Sharpes must be finite and per-observation")
    output = []
    for name, records in sorted(factors.items()):
        row = {
            "name": name,
            "decay_vs_us": {"in": None, "hk": None},
            "decay_metrics_vs_us": {},
            "deflated_sharpe": {m: None for m in ("us", "in", "hk")},
        }
        for market in ("us", "in", "hk"):
            data = records.get(market)
            row[market] = (
                {key: finite(data.get(key)) for key in METRICS} if data else None
            )
            if (
                module is not None
                and data
                and data.get("net_daily_returns_usd") is not None
            ):
                returns = np.asarray(data["net_daily_returns_usd"], dtype=float)
                if (
                    len(returns) < 30
                    or not np.isfinite(returns).all()
                    or returns.std(ddof=1) == 0
                ):
                    raise ValueError(
                        "DSR needs thirty finite, varying net daily returns"
                    )
                dsr = module.deflated_sharpe_ratio(
                    module.sharpe_ratio(returns),
                    n_trials=len(trials),
                    n_observations=len(returns),
                    trial_sharpe_std=float(trials.std(ddof=1)),
                    skew=float(skew(returns, bias=False)),
                    kurtosis=float(kurtosis(returns, fisher=False, bias=False)),
                )
                row["deflated_sharpe"][market] = asdict(dsr)["deflated_sharpe_ratio"]
        for market in ("in", "hk"):
            ratios = {}
            for metric in METRICS:
                numerator = (row[market] or {}).get(metric)
                denominator = (row["us"] or {}).get(metric)
                ratios[metric] = (
                    numerator / denominator
                    if numerator is not None
                    and denominator is not None
                    and abs(denominator) > 1e-12
                    else None
                )
            row["decay_metrics_vs_us"][market] = ratios
            row["decay_vs_us"][market] = ratios["ic_mean"]
        output.append(row)
    return {
        "run_id": b4.get("run_id"),
        "markets": ["us", "in", "hk"],
        "factors": output,
        "market_status": states,
        "decay_definition": "metric_HK_or_India / metric_US; scalar decay is IC mean",
        "dsr_status": (
            "upstream; complete caller-attested daily trial ledger"
            if usable
            else "unavailable: needs daily returns and complete ledger"
        ),
    }


def markdown(report: dict) -> str:
    """Render HK metrics and unavailable comparisons without inventing values."""
    lines = [
        "# B5 Hong Kong comparison",
        "",
        "| Factor | IC | IC IR | Sharpe HKD | Sharpe USD | IC decay / US | DSR |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in report["factors"]:
        hk = row["hk"] or {}
        values = [
            row["name"],
            *(hk.get(m) for m in METRICS),
            row["decay_vs_us"]["hk"],
            row["deflated_sharpe"]["hk"],
        ]
        lines.append(
            "| "
            + " | ".join(
                (
                    "N/A"
                    if value is None
                    else str(value).replace("|", "\\|").replace("\n", " ")
                )
                for value in values
            )
            + " |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    """Convert an explicit B4 JSON into the guide's B5 JSON and Markdown table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--vibe-agent", type=Path)
    parser.add_argument("--trial-ledger", type=Path)
    args = parser.parse_args()
    ledger = json.loads(args.trial_ledger.read_text()) if args.trial_ledger else None
    report = build_report(
        json.loads(args.input.read_text()), agent=args.vibe_agent, trial_ledger=ledger
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    args.output.with_suffix(".md").write_text(markdown(report))


if __name__ == "__main__":
    main()
