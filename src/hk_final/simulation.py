"""Long-only weekly execution with dated HK costs, board lots and real cash."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src.hk_final.features import Panel


def metrics(equity: np.ndarray, initial: float, turnover: float = 0) -> dict:
    """Compute daily zero-risk-free statistics including the initial funding point."""
    values = np.r_[initial, equity]
    returns = values[1:] / values[:-1] - 1
    sd = float(returns.std(ddof=1))
    return {
        "sharpe": float(returns.mean() / sd * np.sqrt(252)) if sd else None,
        "return": float(values[-1] / initial - 1),
        "max_drawdown": float(np.min(values / np.maximum.accumulate(values) - 1)),
        "turnover": float(turnover),
        "n_periods": len(returns),
    }


def simulate(
    panel: Panel,
    schedule: dict,
    start: str,
    end: str,
    initial: float = 7_800_000,
    *,
    seed: int | None = None,
) -> dict:
    """Execute precomputed targets at subsequent opens, never at stale prices.

    Random controls remap identical target weights to eligible names each week.
    Signals never use today's volume; positive observed volume is only an
    execution-availability test. Unknown bars retain holdings and their old mark.
    """
    positions = np.flatnonzero((panel.dates >= start) & (panel.dates <= end))
    cash, holdings = float(initial), np.zeros(len(panel.codes))
    opened = panel.fields["open"].to_numpy(float)
    volume = panel.fields["volume"].to_numpy(float)
    dividends = panel.fields["dividend"].fillna(0).to_numpy(float)
    marks = panel.fields["close"].ffill().to_numpy(float)
    calendar = {int(p): n for n, p in enumerate(schedule["positions"])}
    rng = np.random.default_rng(seed)
    equity, turnover, fees, orders = [], 0.0, 0.0, 0
    lots = panel.lots
    for position in positions:
        cash += float(holdings @ dividends[position])
        if position in calendar:
            k = calendar[position]
            weights = schedule["weights"][k].copy()
            if seed is not None:
                positive = weights[weights > 0]
                eligible = np.flatnonzero(schedule["eligible"][k])
                weights[:] = 0
                weights[rng.permutation(eligible)[: len(positive)]] = positive
            available = (
                np.isfinite(opened[position])
                & (opened[position] > 0)
                & (volume[position] > 0)
            )
            previous = marks[max(0, position - 1)]
            value_at_open = np.where(available, opened[position], previous)
            net = cash + float(holdings @ np.nan_to_num(value_at_open))
            buy_price = np.where(available, opened[position] * 1.001, 1.0)
            target = np.floor(net * weights / buy_price / lots) * lots
            target[~available] = holdings[~available]
            delta = target - holdings
            day = panel.dates[position].date().isoformat()
            duty = 0.0013 if "2021-08-01" <= day < "2023-11-17" else 0.001

            def costs(notional, duty_rate=duty):
                return np.ceil(notional * duty_rate) + notional * (
                    0.00015 + 0.0000565 + 0.00002
                )

            sold = np.maximum(0, -delta)
            sale = sold * np.nan_to_num(opened[position]) * 0.999
            sale_fees = costs(sale)
            cash += float((sale - sale_fees).sum())
            holdings -= sold
            buying = np.maximum(0, delta)
            purchase = buying * buy_price
            purchase_fees = costs(purchase)
            if float((purchase + purchase_fees).sum()) > cash:
                low, high = 0.0, 1.0
                for _ in range(40):
                    mid = (low + high) / 2
                    quantity = np.floor(buying * mid / lots) * lots
                    expense = quantity * buy_price
                    if float((expense + costs(expense)).sum()) <= cash:
                        low = mid
                    else:
                        high = mid
                buying = np.floor(buying * low / lots) * lots
                purchase = buying * buy_price
                purchase_fees = costs(purchase)
            cash -= float((purchase + purchase_fees).sum())
            if cash < -1e-6:
                raise ArithmeticError("Portfolio borrowed cash")
            holdings += buying
            turnover += float((sale + purchase).sum()) / max(net, 1.0)
            fees += float((sale_fees + purchase_fees).sum())
            orders += int((sold > 0).sum() + (buying > 0).sum())
        valuation = marks[position]
        if ((holdings > 0) & ~np.isfinite(valuation)).any():
            raise ValueError("Held position lacks an observed valuation")
        equity.append(cash + float(holdings @ np.nan_to_num(valuation)))
    values = np.asarray(equity)
    fx = panel.fx.iloc[positions].to_numpy(float)
    initial_fx = float(panel.fx.iloc[positions[0]])
    usd = values / fx
    return {
        "equity": values,
        "equity_usd": usd,
        "positions": positions,
        "returns": np.diff(np.r_[initial, values]) / np.r_[initial, values[:-1]],
        "metrics": metrics(values, initial, turnover),
        "usd_metrics": metrics(usd, initial / initial_fx, turnover),
        "total_fees_hkd": fees,
        "orders": orders,
        "terminal_cash": cash,
    }


def rank_ic(panel: Panel, schedule: dict, start: str, end: str) -> dict:
    """Weekly Spearman score versus next rebalance open-to-open cash total return."""
    values = []
    opened = panel.fields["open"].to_numpy(float)
    dividends = panel.fields["dividend"].fillna(0).to_numpy(float)
    for k, position in enumerate(schedule["positions"][:-1]):
        next_position = schedule["positions"][k + 1]
        if panel.dates[position] < pd.Timestamp(start) or panel.dates[
            next_position
        ] > pd.Timestamp(end):
            continue
        with np.errstate(invalid="ignore", divide="ignore"):
            future = (
                opened[next_position]
                + dividends[position + 1 : next_position + 1].sum(axis=0)
            ) / opened[position] - 1
        score = schedule["scores"][k]
        valid = np.isfinite(score) & np.isfinite(future)
        if valid.sum() >= 5 and np.std(score[valid]) > 0 and np.std(future[valid]) > 0:
            values.append(float(spearmanr(score[valid], future[valid]).statistic))
    array = np.asarray(values)
    sd = array.std(ddof=1) if len(array) > 1 else 0
    return {
        "ic_mean": float(array.mean()) if len(array) else None,
        "ic_ir": float(array.mean() / sd) if sd > 0 else None,
        "ic_weeks": len(array),
    }
