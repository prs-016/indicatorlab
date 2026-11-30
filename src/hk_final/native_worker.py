"""Isolated Vibe native confirmation; invoke as a file, not an IndicatorLab import."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd


def main() -> None:
    """Confirm each frozen HK schedule once with native Vibe positions and fills."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vibe-agent", type=Path, required=True)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.vibe_agent.resolve()))
    import exchange_calendars as xcals
    from backtest.cross_market import FXBook, equity_metrics, run_portfolio
    from backtest.cross_market_hk import DatedHKEngine
    from backtest.cross_market_native import NativeSleeve

    args.output.mkdir(parents=True, exist_ok=True)
    research = json.loads((args.study / "metrics.json").read_text())
    calendar = xcals.get_calendar("XHKG", start="2015-01-01", end="2027-01-01")
    confirmations = []
    for result in research["strategies"]:
        strategy = result["strategy"]
        destination = args.output / (strategy + ".json")
        if destination.exists():
            confirmations.append(json.loads(destination.read_text()))
            continue
        input_path = args.study / (strategy + "_native_input.npz")
        with np.load(input_path, allow_pickle=False) as archive:
            data = {name: archive[name] for name in archive.files}
        dates = pd.DatetimeIndex(data["dates"])
        codes = data["codes"].tolist()
        target_dates = dates[data["decision_positions"]].tz_localize(
            "UTC"
        ) - pd.Timedelta(microseconds=1)
        targets = pd.DataFrame(data["weights"], index=target_dates, columns=codes)
        selection = (dates >= "2022-01-01") & (dates <= "2026-10-31")
        chosen = np.flatnonzero(selection)
        frames = {}
        for column, code in enumerate(codes):
            rows, opened = [], []
            for position in chosen:
                if not (
                    np.isfinite(data["open"][position, column])
                    and np.isfinite(data["close"][position, column])
                ):
                    continue
                day = dates[position]
                if not calendar.is_session(day):
                    raise ValueError("Unexpected bar outside the XHKG calendar")
                session = calendar.schedule.loc[day]
                # Sourced B3 late opening, not a 09:30 fill on a suspended morning:
                # https://www.sse.com.cn/services/hkexsc/disclo/announ/c/c_20231009_5727317.shtml
                opened.append(
                    pd.Timestamp("2023-10-09T06:00Z")
                    if str(day.date()) == "2023-10-09"
                    else session.open
                )
                rows.append(
                    {
                        "open": float(data["open"][position, column]),
                        "close": float(data["close"][position, column]),
                        "volume": float(data["volume"][position, column]),
                        "dividend": float(data["dividend"][position, column]),
                        "pre_close": float(data["close"][position - 1, column]),
                        "close_at": session.close,
                    }
                )
            frames[code] = pd.DataFrame(rows, index=pd.DatetimeIndex(opened))
        engine = DatedHKEngine(
            {
                "initial_cash": 0.0,
                "position_adjustment": "rebalance",
                "hk_lot_sizes": dict(zip(codes, data["lots"].astype(int).tolist())),
            }
        )
        sleeve = NativeSleeve(
            engine, "HKD", frames, targets, calendar.is_trading_minute
        )
        rates = pd.Series(data["fx"], index=dates.tz_localize("UTC"))
        initial_fx = float(data["fx"][chosen[0]])
        portfolio = run_portfolio(
            {
                "markets": {"hk": {"weight": 1.0}},
                "rebalance": "weekly",
                "base_currency": "USD",
            },
            {"hk": sleeve},
            FXBook({"HKD": rates}),
            7_800_000 / initial_fx,
            "2022-01-01T00:00Z",
            "2026-10-31T23:59:59.999999Z",
        )
        native = equity_metrics(portfolio.equity.hk_local, 7_800_000)
        difference = native["sharpe"] - result["sharpe"]
        verified = {
            "strategy": strategy,
            "confirmed_at": datetime.now(UTC).isoformat(),
            "native_engine": "backtest.engines.global_equity.GlobalEquityEngine through DatedHKEngine and NativeSleeve",
            "native_local": native,
            "native_usd": portfolio.metrics,
            "research_sharpe": result["sharpe"],
            "sharpe_difference": difference,
            "within_point_one": abs(difference) <= 0.1,
            "fills": len(engine.fill_records),
            "research_orders": result["orders"],
            "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
            "terminal_policy": "Both paths mark open positions, without synthetic terminal sales",
            "difference_explanation": "Native basket reduction/open planning and per-delta lot sizing are retained; the research simulator sizes complete targets before rounding. Compare saved fills/turnover before treating the paths as identical.",
        }
        destination.write_text(json.dumps(verified, indent=2, allow_nan=False) + "\n")
        portfolio.equity.to_csv(args.output / (strategy + "_equity.csv"))
        (args.output / (strategy + "_fills.json")).write_text(
            json.dumps([asdict(f) for f in engine.fill_records], default=str)
        )
        confirmations.append(verified)
        print(
            json.dumps(
                {
                    "stage": "native_confirmed",
                    "strategy": strategy,
                    "difference": difference,
                }
            ),
            flush=True,
        )
    (args.output / "native_confirmation.json").write_text(
        json.dumps(confirmations, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
