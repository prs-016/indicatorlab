"""Generate the Final Week B5 dashboard JSON and human-readable comparison."""

import argparse
import json
from html import escape
from pathlib import Path

from src.hk_final.compare import METRICS, build_report, load_b4

_MARKETS = ("us", "in", "hk")
_COLUMNS = ("IC mean", "IC IR", "LS Sharpe (local)", "LS Sharpe (USD)")


def dashboard_json(report: dict) -> dict:
    """Project the shared B5 computation onto the guide's exact wire schema."""
    run_id = report["run_id"]
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("B5 requires a nonempty B4 run_id")
    row_keys = ("name", *_MARKETS, "decay_vs_us", "deflated_sharpe")
    return {
        "run_id": run_id,
        "markets": list(_MARKETS),
        "factors": [{key: row[key] for key in row_keys} for row in report["factors"]],
    }


def _cell(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return format(value, ".6g")
    return escape(" ".join(str(value).split())).replace("|", "&#124;")


def markdown(report: dict) -> str:
    """Display all metrics and their signed ratios alongside DSR availability."""
    headings = (
        "Factor",
        "Market",
        *_COLUMNS,
        *(label + " / US" for label in _COLUMNS),
        "Deflated Sharpe",
    )
    lines = [
        "# B5 cross-market comparison",
        "",
        f"Run {_cell(report['run_id'])}",
        "",
        "Decay is the signed market-to-US ratio for the same metric.",
        "A dash marks an unavailable result or an inapplicable ratio.",
        "",
        "| " + " | ".join(headings) + " |",
        "| " + " | ".join(["---", "---", *["---:"] * 9]) + " |",
    ]
    for row in report["factors"]:
        for market in _MARKETS:
            ratios = row["decay_metrics_vs_us"].get(market, {})
            values = (
                row["name"],
                market.upper(),
                *((row[market] or {}).get(metric) for metric in METRICS),
                *(ratios.get(metric) for metric in METRICS),
                row["deflated_sharpe"][market],
            )
            lines.append("| " + " | ".join(map(_cell, values)) + " |")
    lines += ["", f"Deflated Sharpe inputs: {_cell(report['dsr_status'])}."]
    for market, state in report["market_status"].items():
        coverage = state.get("coverage") or {}
        if state.get("status") != "ok":
            lines.append(f"- {market.upper()} source did not complete.")
        elif coverage.get("possibly_truncated"):
            lines.append(f"- {market.upper()} B4 factor list may be truncated.")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("b4", type=Path, help="B4 envelope or run index.json")
    parser.add_argument("--json", required=True, type=Path, dest="json_path")
    parser.add_argument("--markdown", required=True, type=Path)
    parser.add_argument("--vibe-agent", type=Path, help="Reviewed Vibe-Trading agent/")
    parser.add_argument("--trial-ledger", type=Path)
    args = parser.parse_args()
    if bool(args.vibe_agent) != bool(args.trial_ledger):
        parser.error("--vibe-agent and --trial-ledger must be supplied together")
    paths = [args.b4, args.json_path, args.markdown]
    if args.trial_ledger:
        paths.append(args.trial_ledger)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("Inputs and outputs must use distinct paths")
    ledger = (
        json.loads(args.trial_ledger.read_text(encoding="utf-8"))
        if args.trial_ledger
        else None
    )
    report = build_report(load_b4(args.b4), agent=args.vibe_agent, trial_ledger=ledger)
    wire = json.dumps(dashboard_json(report), indent=2, allow_nan=False) + "\n"
    table = markdown(report)
    # Exclusive creation keeps a report run from overwriting B4 envelopes or
    # previously published outputs.
    if args.json_path.exists() or args.markdown.exists():
        parser.error("Output files must not already exist")
    for path, contents in ((args.json_path, wire), (args.markdown, table)):
        with path.open("x", encoding="utf-8") as stream:
            stream.write(contents)


if __name__ == "__main__":
    main()
