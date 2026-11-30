"""Frozen, weekly non-momentum research signals; no strategy evaluation here."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.covariance import LedoitWolf

STRATEGIES = (
    "pca_residual_reversion",
    "shrinkage_minimum_variance",
    "downside_risk_balance",
    "liquidity_quality",
    "overnight_gap_reversion",
)
DESCRIPTIONS = {
    STRATEGIES[
        0
    ]: "Buy unusually negative short-horizon residuals after removing three common PCA risk components; this is contrarian, long-only selection, not a market-neutral arbitrage book.",
    STRATEGIES[
        1
    ]: "Allocate to liquid stocks using a long-only, capped minimum-variance portfolio with Ledoit-Wolf covariance shrinkage; no past-return trend is rewarded.",
    STRATEGIES[
        2
    ]: "Prefer stocks with smaller historical tail losses and balance their downside risk; the allocation uses downside deviation rather than a momentum forecast.",
    STRATEGIES[
        3
    ]: "Prefer low price-impact and high-low spread proxies with smaller tail risk; this is a liquidity-quality portfolio, not a return-trend rule.",
    STRATEGIES[
        4
    ]: "Buy stocks with unusually negative recent overnight gaps after removing market exposure, expecting partial reversal rather than continuation.",
}


@dataclass
class Panel:
    """Unfilled execution observations and adjusted-close research inputs."""

    dates: pd.DatetimeIndex
    codes: list[str]
    fields: dict[str, pd.DataFrame]
    benchmark: pd.Series
    fx: pd.Series
    lots: np.ndarray
    manifest: dict


def digest(path: Path) -> str:
    """Return a file's SHA-256 for immutable input/source registration."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_panel(source: Path) -> Panel:
    """Load the 95 saved histories, retaining IPO/missingness and the October cutoff.

    No downloads, provider repairs or writes to original research files occur.
    Existing audit digests are checked before any new study is registered.
    """
    audit = json.loads((source / "docs/HK_FINAL_K0_AUDIT.json").read_text())
    records = audit["full_operational_roster_history"]["records"]
    benchmark_path = source / "data/hk_week4/prices/INDEX_HSI.parquet"
    fx_path = source / "data/hk_week4/prices/HKD=X.parquet"
    benchmark = pd.read_parquet(benchmark_path)["close"].sort_index()
    benchmark.index = pd.to_datetime(benchmark.index).tz_localize(None)
    benchmark = benchmark.loc["2015-01-01":"2026-10-31"]
    calendar = xcals.get_calendar("XHKG", start="2015-01-01", end="2027-01-01")
    placeholders = benchmark[benchmark.isna()].index
    if any(calendar.is_session(day) for day in placeholders):
        raise ValueError("An unexplained missing HSI close needs source review")
    # The original vendor archive retains three empty pre-reform closure rows.
    # A trading-session lookback must exclude them, without editing raw inputs.
    benchmark = benchmark.dropna()
    dates = benchmark.index
    columns = {
        key: {}
        for key in ("open", "high", "low", "close", "adj_close", "volume", "dividend")
    }
    mappings = {
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "adj_close": "Adj Close",
        "volume": "Volume",
        "dividend": "Dividends",
    }
    manifest = {
        "excluded_nontrading_benchmark_placeholders": [
            str(day.date()) for day in placeholders
        ],
        "stocks": {},
        "source": "existing frozen Yahoo retrieval; no point-in-time membership claim",
        "benchmark_sha256": digest(benchmark_path),
        "fx_sha256": digest(fx_path),
    }
    for record in records:
        path = source / record["file"]
        actual_hash = digest(path)
        if actual_hash != record["sha256"]:
            raise ValueError(
                f"Source changed since the prior audit: {record['symbol']}"
            )
        frame = pd.read_csv(path, index_col="Date", parse_dates=True).sort_index()
        frame.index = frame.index.tz_localize(None)
        if frame.index.has_duplicates:
            raise ValueError("Duplicate price dates")
        frame = frame.loc[:"2026-10-31"]
        for key, column in mappings.items():
            columns[key][record["symbol"]] = frame[column].reindex(dates)
        manifest["stocks"][record["symbol"]] = {
            "sha256": actual_hash,
            "first_date": str(frame.index.min().date()),
            "last_date": str(frame.index.max().date()),
            "bars": len(frame),
            "research_rows_after_cutoff": 0,
        }
    fields = {key: pd.DataFrame(value, index=dates) for key, value in columns.items()}
    codes = list(fields["close"].columns)
    lots_path = source / "config/hk_board_lots_2026-11-12.csv"
    lots = pd.read_csv(lots_path).set_index("symbol")["board_lot"]
    if not set(codes).issubset(lots.index):
        raise ValueError(
            "Missing lot inputs; explicitly approve a fallback before research"
        )
    manifest["lots_sha256"] = digest(lots_path)
    manifest["roster_sha256"] = digest(
        source / "config/hsi_constituents_2026-11-04.csv"
    )
    fx = pd.read_parquet(fx_path)["close"].sort_index()
    fx.index = pd.to_datetime(fx.index).tz_localize(None)
    # Conservative research convention, not a claim of actual provider publication:
    # a date-labelled FX close becomes usable at next UTC midnight.
    fx.index = fx.index + pd.Timedelta(days=1)
    fx = fx.reindex(fx.index.union(dates)).sort_index().ffill().reindex(dates)
    if fx.isna().any() or (fx <= 0).any():
        raise ValueError("Missing prior HKD/USD observations")
    return Panel(
        dates,
        codes,
        fields,
        benchmark,
        fx,
        lots.reindex(codes).to_numpy(float),
        manifest,
    )


def capped_weights(
    values: np.ndarray, budget: float = 0.95, cap: float = 0.1
) -> np.ndarray:
    """Allocate nonnegative scores with a hard per-name cap; retain residual cash."""
    values = np.maximum(0, np.nan_to_num(values, nan=0, posinf=0, neginf=0))
    result = np.zeros_like(values, dtype=float)
    active = values > 0
    remaining = min(budget, cap * active.sum())
    for _ in range(len(values) + 1):
        if not active.any() or remaining <= 1e-12:
            break
        requested = values[active] / values[active].sum() * remaining
        indices = np.flatnonzero(active)
        bound = requested > cap
        if not bound.any():
            result[indices] = requested
            break
        fixed = indices[bound]
        result[fixed] = cap
        remaining -= cap * len(fixed)
        active[fixed] = False
    return result


def decision(
    panel: Panel, position: int, strategy: str, ablation: str | None = None
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Use only observations strictly before this execution row to form weights.

    Returns weights, cross-sectional score, and the eligible historical universe.
    Models and thresholds are fixed before any train/test metrics are calculated.
    """
    if strategy not in STRATEGIES or ablation not in {None, "primary", "equal_weight"}:
        raise ValueError("Unknown frozen strategy or ablation")
    n = len(panel.codes)
    empty = (np.zeros(n), np.full(n, np.nan), np.zeros(n, dtype=bool))
    if position < 127:
        return empty
    fields = panel.fields
    close = fields["adj_close"].iloc[position - 128 : position]
    returns = close.pct_change(fill_method=None).iloc[-126:]
    dollar_volume = (
        (fields["close"] * fields["volume"]).iloc[position - 63 : position].median()
    )
    eligible = returns.notna().all() & (dollar_volume >= 5_000_000)
    eligible &= returns.abs().max() < 0.4
    indices = np.flatnonzero(eligible.to_numpy())
    if len(indices) < 5:
        return empty
    matrix = returns.iloc[:, indices].to_numpy(float)
    risk = np.maximum(matrix[-20:].std(axis=0, ddof=1), 0.002)
    selected = np.arange(len(indices))
    raw = None
    if strategy == "pca_residual_reversion":
        centered = matrix - matrix.mean(axis=0)
        if ablation == "primary":
            common = centered.mean(axis=1, keepdims=True)
            betas = np.linalg.lstsq(common, centered, rcond=None)[0]
            residual = centered - common @ betas
        else:
            _, _, components = np.linalg.svd(centered, full_matrices=False)
            loading = components[: min(3, len(indices) - 1)].T
            residual = centered - centered @ loading @ loading.T
        score = -residual[-5:].sum(axis=0) / np.maximum(
            residual[-20:].std(axis=0, ddof=1) * np.sqrt(5), 0.002
        )
        selected = np.argsort(-score, kind="stable")[:10]
        selected = selected[score[selected] > 0]
    elif strategy == "shrinkage_minimum_variance":
        selected = np.argsort(-dollar_volume.iloc[indices].to_numpy(), kind="stable")[
            :30
        ]
        covariance = LedoitWolf().fit(matrix[:, selected]).covariance_
        if ablation == "primary":
            covariance = np.diag(np.diag(covariance))
        count = len(selected)
        fit = minimize(
            lambda w: float(w @ covariance @ w * 10000),
            np.full(count, 1 / count),
            method="SLSQP",
            bounds=[(0, max(0.1, 1 / count))] * count,
            constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
            options={"maxiter": 200, "ftol": 1e-10},
        )
        if not fit.success:
            raise ValueError("Frozen minimum-variance solver did not converge")
        raw = np.maximum(0, fit.x)
        score = np.full(len(indices), np.nan)
        score[selected] = raw
    elif strategy == "downside_risk_balance":
        tail = -np.mean(
            np.sort(matrix, axis=0)[: max(1, int(0.05 * len(matrix)))], axis=0
        )
        score = -tail
        selected = np.argsort(-score, kind="stable")[:20]
        downside = np.sqrt(np.mean(np.minimum(matrix, 0) ** 2, axis=0))
        if ablation == "primary":
            downside = matrix.std(axis=0, ddof=1)
        raw = 1 / np.maximum(downside[selected], 0.002)
    elif strategy == "liquidity_quality":
        prices = fields["close"].iloc[position - 126 : position, indices]
        volume = fields["volume"].iloc[position - 126 : position, indices]
        impact = (
            (returns.iloc[:, indices].abs() / (prices * volume).replace(0, np.nan))
            .tail(20)
            .mean()
        )
        high = fields["high"].iloc[position - 127 : position, indices]
        low = fields["low"].iloc[position - 127 : position, indices]
        beta = np.log(high / low).pow(2).rolling(2).sum()
        gamma = np.log(high.rolling(2).max() / low.rolling(2).min()).pow(2)
        denominator = 3 - 2 * np.sqrt(2)
        alpha = (
            (np.sqrt(2 * beta) - np.sqrt(beta)) / denominator
            - np.sqrt(gamma / denominator)
        ).clip(lower=0)
        spread = (2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))).tail(20).mean()
        tail = pd.Series(
            -np.mean(np.sort(matrix, axis=0)[:6], axis=0), index=impact.index
        )
        components = [(-impact).rank(pct=True), (-tail).rank(pct=True)]
        if ablation != "primary":
            components.append((-spread).rank(pct=True))
        score = pd.concat(components, axis=1).mean(axis=1).to_numpy()
        selected = np.argsort(-score, kind="stable")[:10]
    else:
        opened = fields["open"].iloc[position - 64 : position, indices]
        previous = fields["close"].shift(1).iloc[position - 64 : position, indices]
        gaps = np.log(opened / previous).to_numpy(float)
        common = np.nanmean(gaps, axis=1)
        demeaned = common - np.nanmean(common)
        betas = np.nanmean(
            (gaps - np.nanmean(gaps, axis=0)) * demeaned[:, None], axis=0
        ) / max(float(np.nanmean(demeaned**2)), 1e-8)
        if ablation == "primary":
            betas = np.zeros_like(betas)
        residual = gaps - common[:, None] * betas
        score = -np.nanmean(residual[-5:], axis=0) / np.maximum(
            np.nanstd(residual, axis=0), 0.002
        )
        selected = np.argsort(-score, kind="stable")[:10]
        selected = selected[score[selected] > 0]
    if raw is None:
        raw = 1 / risk[selected]
    if ablation == "equal_weight":
        raw = np.ones(len(selected))
    weights, scores = np.zeros(n), np.full(n, np.nan)
    weights[indices[selected]] = capped_weights(np.asarray(raw, dtype=float))
    scores[indices] = score
    return weights, scores, eligible.to_numpy()


def schedules(panel: Panel, strategy: str, ablation: str | None = None) -> dict:
    """Precompute weekly decisions without reading any future holding return."""
    iso = panel.dates.isocalendar()
    weeks = list(zip(iso.year, iso.week))
    positions = [
        i
        for i in range(1, len(weeks))
        if weeks[i] != weeks[i - 1] and panel.dates[i] >= pd.Timestamp("2016-06-01")
    ]
    rows = [decision(panel, i, strategy, ablation) for i in positions]
    return {
        "positions": np.array(positions),
        "weights": np.array([r[0] for r in rows]),
        "scores": np.array([r[1] for r in rows]),
        "eligible": np.array([r[2] for r in rows]),
    }
