"""Part 1 of the any-stock search (Attention check): baseline, ratio, z-score and spike flags per week.

Implements the final-week contract's definitions exactly. For week t with count c(t), N =
`spike.baseline_weeks` (config.yaml):

- baseline(t): mean of c over the N full weeks before t (t excluded).
- sd(t): sample standard deviation of those N weeks, floored at max(1, 0.1 x baseline).
- full week: ratio = c / baseline, z = (c - baseline) / sd.
- current partial week (days_covered < 7): daily rates. rate = c / days_covered, base_rate = baseline / 7,
  ratio = rate / base_rate, z = (rate - base_rate) / (sd / 7).
- is_spike: ratio >= spike.ratio and baseline >= spike.min_weekly_mentions (Reddit) or
  spike.min_weekly_views (Wikipedia). A source whose current baseline is below that minimum is
  "not_enough_chatter" and gets no spike flags at all.
- weeks_elevated: consecutive weeks, ending at the current one, with ratio >= 1.
- trend: slope of the last 4 weekly ratios: rising, falling, or flat if |slope| < 0.05.
- research_grade: the week ends before holdout_start (on or before 2026-10-31).

This is the live dashboard rule, not the research spike rule (median baseline and robust z, in
src/wiki_attention.flag_spikes). `python -m src.analyze.metrics check AAPL MSFT NVDA` measures how
often the two agree on the stored Wikipedia weeks.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

import numpy as np
import pandas as pd

from src import config

FULL_WEEK_DAYS = 7
SD_FLOOR_ABS = 1.0          # sd floor: at least 1 ...
SD_FLOOR_FRAC = 0.1         # ... and at least 10% of the baseline, so a flat series doesn't divide by ~0
ELEVATED_RATIO = 1.0        # weeks_elevated counts weeks at or above the normal level
TREND_WEEKS = 4             # trend: slope of the last 4 weekly ratios ...
TREND_FLAT = 0.05           # ... flat below this absolute slope (ratio per week)
SOURCE_MIN = {"reddit": "min_weekly_mentions", "wikipedia": "min_weekly_views",
              "wiki_hi": "min_weekly_views", "wiki_zh": "min_weekly_views"}
SUMMARY_NAME = {"reddit": ("Reddit chatter", "is", "mentions"), "wikipedia": ("Wikipedia views", "are", "views")}


def research_grade(week: str | date, holdout: date | None = None) -> bool:
    """True if the week (labelled by its Monday) ends before the research cutoff."""
    holdout = holdout or config.holdout_start()
    return pd.Timestamp(week).date() + timedelta(days=FULL_WEEK_DAYS) <= holdout


def trend(ratios: list[float | None]) -> str:
    """'rising', 'falling' or 'flat' from the least-squares slope of the last TREND_WEEKS ratios."""
    y = [r for r in ratios[-TREND_WEEKS:] if r is not None]
    if len(y) < 2:
        return "flat"
    slope = np.polyfit(np.arange(len(y)), y, 1)[0]
    return "flat" if abs(slope) < TREND_FLAT else "rising" if slope > 0 else "falling"


def week_rows(weeks: list[dict], minimum: float, rule: dict | None = None) -> list[dict]:
    """Every week with count, baseline, ratio, z, is_spike and research_grade, in input order.

    `weeks` is the contract's weekly series: [{"week", "count", "days_covered"}], oldest first. A week
    without N full weeks before it has baseline, ratio and z None and is never a spike.
    """
    rule = rule or config.spike_rule()
    n = rule["baseline_weeks"]
    full: list[float] = []                 # counts of the full weeks seen so far
    out = []
    for w in weeks:
        c, days = float(w["count"]), int(w.get("days_covered", FULL_WEEK_DAYS))
        row = {"week": w["week"], "count": w["count"], "days_covered": days, "baseline": None,
               "ratio": None, "z": None, "is_spike": False, "research_grade": research_grade(w["week"])}
        if len(full) >= n:
            past = np.array(full[-n:])
            base = float(past.mean())
            sd = max(float(past.std(ddof=1)), SD_FLOOR_ABS, SD_FLOOR_FRAC * base)
            row["baseline"] = base
            if days < FULL_WEEK_DAYS:      # current partial week: compare daily rates
                rate, base_rate = c / days, base / FULL_WEEK_DAYS
                row["ratio"] = rate / base_rate if base_rate > 0 else None
                row["z"] = (rate - base_rate) / (sd / FULL_WEEK_DAYS)
            else:
                row["ratio"] = c / base if base > 0 else None
                row["z"] = (c - base) / sd
            row["is_spike"] = row["ratio"] is not None and row["ratio"] >= rule["ratio"] and base >= minimum
        if days >= FULL_WEEK_DAYS:
            full.append(c)
        out.append(row)
    return out


def source_metrics(series: dict, rule: dict | None = None) -> dict:
    """Part 1 block for one source: {"status", "current", "weeks"} from a weekly series dict.

    status is "ok", or "not_enough_chatter" when the current week's baseline is below the source's
    minimum (or there is no baseline yet); then no week is flagged as a spike.
    """
    rule = rule or config.spike_rule()
    minimum = rule[SOURCE_MIN[series["source"]]]
    rows = week_rows(series["weeks"], minimum, rule)
    if not rows:
        return {"status": "not_enough_chatter", "current": {}, "weeks": []}
    last = rows[-1]
    status = "ok" if last["baseline"] is not None and last["baseline"] >= minimum else "not_enough_chatter"
    if status != "ok":
        for r in rows:
            r["is_spike"] = False
    elevated = 0
    for r in reversed(rows):
        if r["ratio"] is None or r["ratio"] < ELEVATED_RATIO:
            break
        elevated += 1
    current = {"week": last["week"], "ratio": last["ratio"], "z": last["z"], "is_spike": last["is_spike"],
               "weeks_elevated": elevated, "trend": trend([r["ratio"] for r in rows])}
    return {"status": status, "current": current, "weeks": rows}


def spike_weeks(part1: dict, limit: int | None = None) -> list[str]:
    """Weeks flagged in Reddit or Wikipedia (the sources that set spikes), newest first, at most `limit`."""
    weeks = {r["week"] for s in ("reddit", "wikipedia") for r in part1.get(s, {}).get("weeks", [])
             if r["is_spike"]}
    return sorted(weeks, reverse=True)[:limit]


def _phrase(source: str, block: dict, rule: dict) -> str:
    name, verb, unit = SUMMARY_NAME[source]
    status = block.get("status")
    if status == "not_enough_chatter":
        return f"not enough {name} to judge (under {rule[SOURCE_MIN[source]]:,} {unit} a week)"
    cur = block.get("current") or {}
    if status != "ok" or cur.get("ratio") is None:
        return f"{name} unavailable"
    text = f"{name} {verb} {cur['ratio']:.1f}× normal"
    if cur["trend"] != "flat":
        text += f" and {cur['trend']}"
    if cur["weeks_elevated"] >= 2:
        text += f" for {cur['weeks_elevated']} weeks"
    return text


def build_summary(part1: dict, rule: dict | None = None) -> str:
    """One templated sentence from the Part 1 numbers (never written by Gemini, so always correct).

    e.g. "Reddit chatter is 2.4× normal and rising for 2 weeks; Wikipedia views are 1.6× normal."
    """
    rule = rule or config.spike_rule()
    parts = [_phrase(s, part1[s], rule) for s in ("reddit", "wikipedia") if s in part1]
    if not parts:
        return ""
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


def agreement(stored: pd.DataFrame, rule: dict | None = None) -> pd.DataFrame:
    """Live-rule flags next to the stored research flags for one stock's Wikipedia weeks.

    `stored` is one ticker's rows of processed/wiki_weekly.parquet (week, value, spike). Weeks without
    a stored baseline or a live baseline are left out of the comparison.
    """
    rule = rule or config.spike_rule()
    s = stored.sort_values("week")
    series = [{"week": str(pd.Timestamp(w).date()), "count": v, "days_covered": FULL_WEEK_DAYS}
              for w, v in zip(s["week"], s["value"].fillna(0))]
    rows = pd.DataFrame(week_rows(series, rule["min_weekly_views"], rule))
    out = pd.DataFrame({"week": rows["week"], "live": rows["is_spike"], "live_baseline": rows["baseline"],
                        "stored": s["spike"].to_numpy(), "stored_baseline": s["baseline"].to_numpy()})
    return out.dropna(subset=["live_baseline", "stored_baseline"]).reset_index(drop=True)


def main(argv: list[str] | None = None) -> None:
    """`check TICKER ...`: agreement of the live rule with the stored Wikipedia spike table."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("step", choices=["check"])
    p.add_argument("tickers", nargs="+")
    a = p.parse_args(argv)
    weekly = pd.read_parquet(config.ROOT / "data" / "processed" / "wiki_weekly.parquet")
    for t in a.tickers:
        g = agreement(weekly[weekly["ticker"] == t])
        both, live, stored = (g["live"] & g["stored"]).sum(), g["live"].sum(), g["stored"].sum()
        print(f"{t}: {len(g)} weeks, {(g['live'] == g['stored']).mean():.1%} agree; spikes live {live}, "
              f"stored {stored}, both {both}")


if __name__ == "__main__":
    main()
