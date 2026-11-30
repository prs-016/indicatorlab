"""Prepare a dated real-data B6 sample and run its native sleeves in isolation.

A reviewed historical NSE session inventory is not available for this period.
The saved sample discloses an observed-bar regular-hours approximation; the
optional shared SessionCalendar hook supports a supplied reviewed inventory.
Neither is a claim of joint B3 acceptance or full historical index membership.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def reviewed_india_calendar(path: Path):
    """Reuse Jamal's strict SessionCalendar without mixing src namespaces."""
    module_path = Path(__file__).parents[1] / "live/india.py"
    spec = importlib.util.spec_from_file_location(
        "hk_final_india_calendar_contract", module_path
    )
    if spec is None or spec.loader is None:
        raise ValueError("Shared India SessionCalendar implementation unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.SessionCalendar.from_file(path)


def prepare(
    source: Path,
    india: Path,
    study: Path,
    agent: Path,
    output: Path,
    india_calendar: Path | None = None,
) -> Path:
    """Freeze a TRAIN-selected rule on real 95-HK/10-US/10-India price inputs."""
    from src.hk_final.features import Panel, digest, load_panel, schedules

    output.mkdir(parents=True, exist_ok=False)
    nominee = json.loads((study / "train_selection.json").read_text())["strategy"]
    hk = load_panel(source)
    panels, provenance = {"hk": hk}, {"hk": hk.manifest}
    us_codes = [
        "AAPL",
        "MSFT",
        "NVDA",
        "TSLA",
        "AMZN",
        "META",
        "GOOGL",
        "AMD",
        "NFLX",
        "JPM",
    ]
    india_manifest = json.loads((india / "manifest.json").read_text())
    in_codes = sorted(c for c in india_manifest["frames"] if c.endswith(".NS"))
    for market, codes in (("us", us_codes), ("in", in_codes)):
        records, source_hashes = {}, {}
        for code in codes:
            path = (source / "data/hk_week4/prices" if market == "us" else india) / (
                code + ".parquet"
            )
            frame = pd.read_parquet(path).sort_index()
            frame.index = pd.to_datetime(frame.index).tz_localize(None)
            records[code] = frame.loc["2015-01-01":"2026-10-31"]
            source_hashes[code] = digest(path)
        dates = pd.DatetimeIndex(
            sorted(set().union(*(set(f.index) for f in records.values())))
        )
        fields = {}
        for name in ("open", "high", "low", "close", "adj_close", "volume", "dividend"):
            fields[name] = pd.DataFrame(
                {
                    c: (
                        f[name]
                        if name in f
                        else (f.close if name == "adj_close" else f.close * 0)
                    ).reindex(dates)
                    for c, f in records.items()
                },
                index=dates,
            )
        if market == "us":
            benchmark = pd.read_parquet(
                source / "data/hk_week4/prices/SPY.parquet"
            ).close.reindex(dates)
            fx = pd.Series(1.0, index=dates)
        else:
            benchmark = fields["close"].mean(axis=1)  # not labelled a NIFTY index
            rates = pd.read_parquet(india / "INR=X.parquet").close
            rates.index = pd.to_datetime(rates.index).tz_localize(None) + pd.Timedelta(
                days=1
            )
            fx = (
                rates.reindex(rates.index.union(dates))
                .sort_index()
                .ffill()
                .reindex(dates)
            )
        panels[market] = Panel(
            dates, codes, fields, benchmark, fx, np.ones(len(codes)), {}
        )
        provenance[market] = {
            "input_hashes": source_hashes,
            "basis": (
                "saved split-adjusted OHLC with dividend cash"
                if market == "us"
                else "Vibe loader total-return-adjusted OHLC; no separate dividend cash"
            ),
            "universe": "ten-name illustrative liquid cohort, not a historical index membership panel",
        }
    jobs = {}
    for market, panel in panels.items():
        plan = schedules(panel, nominee)
        destination = output / (market + ".npz")
        np.savez_compressed(
            destination,
            dates=panel.dates.values,
            codes=np.array(panel.codes),
            lots=panel.lots,
            open=panel.fields["open"].to_numpy(),
            close=panel.fields["close"].to_numpy(),
            volume=panel.fields["volume"].to_numpy(),
            dividend=panel.fields["dividend"].fillna(0).to_numpy(),
            fx=panel.fx.to_numpy(),
            decision_positions=plan["positions"],
            weights=plan["weights"],
        )
        jobs[market] = {"file": str(destination), "sha256": digest(destination)}
    contract = {
        "india_calendar_file": (
            str(india_calendar.resolve()) if india_calendar else None
        ),
        "strategy": nominee,
        "selection": "frozen HK TRAIN nominee; no TEST selection",
        "vibe_agent": str(agent),
        "jobs": jobs,
        "provenance": provenance,
        "allocation": {
            "markets": {
                "us": {"weight": 0.4},
                "in": {"weight": 0.3},
                "hk": {"weight": 0.3},
            },
            "rebalance": "weekly",
            "base_currency": "USD",
        },
        "limits": [
            "Exploratory new user study, not verified team final rules",
            "Dated survivorship-biased universe and current historical lots",
            "India B3 calendar and publication-time hook still need Jamal acceptance; sample uses observed vendor weekdays at regular hours and omits unverified weekend sessions",
            "India adjusted-price units make historical lot/cost cash estimates approximate; original India cost model is retained",
            "FX date closes are conservatively usable next UTC midnight; no actual publication-time certification or FX execution-spread model",
            "Vibe discarded 118 invalid bars during sample acquisition; raw observations are not repaired or inserted",
        ],
    }
    path = output / "job.json"
    path.write_text(json.dumps(contract, indent=2) + "\n")
    return path


def worker(job_path: Path, output: Path, start: str) -> None:
    """Run a self-financing native three-market example, with explicit limits."""
    job = json.loads(job_path.read_text())
    india_sessions = (
        reviewed_india_calendar(Path(job["india_calendar_file"]))
        if job.get("india_calendar_file")
        else None
    )
    sys.path.insert(0, job["vibe_agent"])
    import exchange_calendars as xcals
    from backtest.cross_market import FXBook, run_portfolio
    from backtest.cross_market_hk import DatedHKEngine
    from backtest.cross_market_native import NativeSleeve
    from backtest.engines.global_equity import GlobalEquityEngine
    from backtest.engines.india_equity import IndiaEquityEngine

    output.mkdir(parents=True, exist_ok=False)
    sleeves, rates, counts = {}, {}, {}
    for market, item in job["jobs"].items():
        import hashlib

        path = Path(item["file"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Frozen sample input changed")
        with np.load(path, allow_pickle=False) as archive:
            data = {k: archive[k] for k in archive.files}
        dates = pd.DatetimeIndex(data["dates"])
        codes = data["codes"].tolist()
        decisions = dates[data["decision_positions"]].tz_localize("UTC") - pd.Timedelta(
            microseconds=1
        )
        targets = pd.DataFrame(data["weights"], index=decisions, columns=codes)
        chosen = np.flatnonzero((dates >= start) & (dates <= "2026-10-31"))
        event_times = {}
        calendar = (
            xcals.get_calendar(
                "XNYS" if market == "us" else "XHKG",
                start="2015-01-01",
                end="2027-01-01",
            )
            if market != "in"
            else None
        )
        skipped = []
        for position in chosen:
            day = dates[position]
            if market == "in":
                if india_sessions is not None:
                    intervals = india_sessions.sessions.get(day.date())
                    if intervals is None:
                        raise ValueError(
                            f"Reviewed India calendar does not cover {day.date()}"
                        )
                    if not intervals:
                        skipped.append(str(day.date()))
                        continue
                    opened = (
                        pd.Timestamp.combine(day.date(), intervals[0][0])
                        .tz_localize("Asia/Kolkata")
                        .tz_convert("UTC")
                    )
                    closed = (
                        pd.Timestamp.combine(day.date(), intervals[-1][1])
                        .tz_localize("Asia/Kolkata")
                        .tz_convert("UTC")
                    )
                elif day.dayofweek >= 5:
                    skipped.append(str(day.date()))
                    continue
                else:
                    opened = pd.Timestamp(
                        str(day.date()) + " 09:15", tz="Asia/Kolkata"
                    ).tz_convert("UTC")
                    closed = pd.Timestamp(
                        str(day.date()) + " 15:30", tz="Asia/Kolkata"
                    ).tz_convert("UTC")
            else:
                if not calendar.is_session(day):
                    skipped.append(str(day.date()))
                    continue
                session = calendar.schedule.loc[day]
                opened, closed = session.open, session.close
                if market == "hk" and str(day.date()) == "2023-10-09":
                    opened = pd.Timestamp("2023-10-09T06:00Z")
            event_times[position] = (opened, closed)
        frames = {}
        for column, code in enumerate(codes):
            rows, index = [], []
            for position, (opened, closed) in event_times.items():
                if not (
                    np.isfinite(data["open"][position, column])
                    and np.isfinite(data["close"][position, column])
                ):
                    continue
                index.append(opened)
                rows.append(
                    {
                        "open": data["open"][position, column],
                        "close": data["close"][position, column],
                        "volume": data["volume"][position, column],
                        "dividend": data["dividend"][position, column],
                        "pre_close": data["close"][max(0, position - 1), column],
                        "close_at": closed,
                    }
                )
            frames[code] = pd.DataFrame(rows, index=pd.DatetimeIndex(index))
        config = {"initial_cash": 0.0, "position_adjustment": "rebalance"}
        if market == "hk":
            config["hk_lot_sizes"] = dict(zip(codes, data["lots"].astype(int).tolist()))
            engine = DatedHKEngine(config)
        else:
            engine = (
                GlobalEquityEngine(config)
                if market == "us"
                else IndiaEquityEngine(config)
            )
        allowed = {opened for opened, _ in event_times.values()}
        currency = {"us": "USD", "in": "INR", "hk": "HKD"}[market]
        hook = (
            india_sessions.is_open
            if market == "in" and india_sessions is not None
            else allowed.__contains__
        )
        sleeves[market] = NativeSleeve(engine, currency, frames, targets, hook)
        if market != "us":
            # An initial missing rate is unavailable, never back-filled. The
            # FXBook still rejects a run that actually needs it before publication.
            rates[currency] = pd.Series(
                data["fx"], index=dates.tz_localize("UTC")
            ).dropna()
        counts[market] = {
            "instruments": len(codes),
            "excluded_non_sessions_or_unverified_weekends": skipped,
        }
    result = run_portfolio(
        job["allocation"],
        sleeves,
        FXBook(rates),
        1_000_000,
        start + "T00:00Z",
        "2026-10-31T23:59:59.999999Z",
    )
    result.equity.to_csv(output / "equity_curve.csv")
    report = {
        "status": "provisional_real_data_sample",
        "strategy": job["strategy"],
        "start": start,
        "end": "2026-10-31",
        **result.metrics,
        "config": job["allocation"],
        "coverage": counts,
        "native_fills": {m: len(s.engine.fill_records) for m, s in sleeves.items()},
        "provenance": job["provenance"],
        "limits": job["limits"],
        "decision": "DEFER: not the team-final strategy; India B3 acceptance remains pending",
    }
    (output / "metrics.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    (output / "transfers.json").write_text(
        json.dumps(result.transfers, indent=2) + "\n"
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(11, 6))
    ax.plot(
        pd.to_datetime(result.equity.index),
        result.equity.equity_usd / 1_000_000,
        label="Total USD portfolio",
        color="black",
    )
    for market in ("us", "in", "hk"):
        ax.plot(
            pd.to_datetime(result.equity.index),
            result.equity[market + "_usd"] / 1_000_000,
            label=market.upper() + " USD sleeve",
            alpha=0.8,
        )
    ax.set(
        title="Provisional three-market native sample; India calendar acceptance pending",
        ylabel="USD / initial USD capital",
    )
    ax.legend()
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(output / "equity_curve.png", dpi=160)
    plt.close(fig)
    print(
        json.dumps(
            {
                "stage": "three_market_complete",
                "start": start,
                "sharpe": result.metrics["sharpe"],
                "fills": report["native_fills"],
            }
        ),
        flush=True,
    )


def main() -> None:
    """Prepare or execute explicit dated sample inputs without broker/AWS access."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--india", type=Path)
    parser.add_argument("--study", type=Path)
    parser.add_argument("--vibe-agent", type=Path)
    parser.add_argument("--india-calendar", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start", default="2022-01-01")
    args = parser.parse_args()
    if args.worker:
        worker(args.worker, args.output, args.start)
    else:
        path = prepare(
            args.source,
            args.india,
            args.study,
            args.vibe_agent,
            args.output / "private_inputs",
            args.india_calendar,
        )
        for start, name in (("2016-01-01", "b6_demo"), ("2022-01-01", "cross_market")):
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    __file__,
                    "--worker",
                    str(path),
                    "--start",
                    start,
                    "--output",
                    str(args.output / name),
                ],
                check=True,
            )


if __name__ == "__main__":
    main()
