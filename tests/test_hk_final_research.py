"""Causality, whole lots and hand-calculated cash fees for the new study."""

import numpy as np
import pandas as pd
import pytest

from src.hk_final.features import STRATEGIES, Panel, capped_weights, decision
from src.hk_final.simulation import simulate


def synthetic(n=30, rows=160):
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2020-01-01", periods=rows)
    codes = [f"{i:04d}.HK" for i in range(n)]
    close = pd.DataFrame(
        100 * np.exp(np.cumsum(rng.normal(0, 0.01, (rows, n)), axis=0)),
        index=dates,
        columns=codes,
    )
    fields = {
        "close": close,
        "adj_close": close.copy(),
        "open": close.shift(1).fillna(100),
        "high": close * 1.02,
        "low": close * 0.98,
        "volume": close * 0 + 1_000_000,
        "dividend": close * 0,
    }
    return Panel(
        dates,
        codes,
        fields,
        close.mean(axis=1),
        pd.Series(7.8, index=dates),
        np.full(n, 100.0),
        {},
    )


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_future_prices_cannot_change_an_earlier_decision(strategy):
    panel = synthetic()
    before = decision(panel, 140, strategy)
    for frame in panel.fields.values():
        frame.iloc[140:] *= 3
    after = decision(panel, 140, strategy)
    for left, right in zip(before, after):
        np.testing.assert_allclose(left, right, equal_nan=True)
    assert before[0].sum() <= 0.95 + 1e-10
    assert before[0].max() <= 0.1 + 1e-10


def test_waterfill_retains_cash_and_respects_cap():
    np.testing.assert_allclose(capped_weights(np.array([1.0, 1.0])), [0.1, 0.1])
    weights = capped_weights(np.r_[100.0, np.ones(20)])
    assert weights.sum() == pytest.approx(0.95)
    assert weights.max() <= 0.1


def test_no_history_cannot_trade_and_missing_bar_is_not_filled():
    panel = synthetic(n=1, rows=3)
    panel.fields["open"].iloc[:] = 100
    panel.fields["close"].iloc[:] = 100
    panel.fields["volume"].iloc[:] = 1_000_000
    panel.fields["open"].iloc[1] = np.nan
    schedule = {
        "positions": np.array([1]),
        "weights": np.array([[0.5]]),
        "eligible": np.array([[True]]),
    }
    result = simulate(
        panel, schedule, str(panel.dates[0].date()), str(panel.dates[-1].date()), 100000
    )
    assert result["orders"] == 0
    assert result["equity"].tolist() == [100000] * 3


def test_whole_lot_fee_and_slippage_hand_calculation():
    panel = synthetic(n=1, rows=3)
    for key in ("open", "close"):
        panel.fields[key].iloc[:] = 100
    schedule = {
        "positions": np.array([0]),
        "weights": np.array([[0.25]]),
        "eligible": np.array([[True]]),
    }
    result = simulate(
        panel, schedule, str(panel.dates[0].date()), str(panel.dates[-1].date()), 100000
    )
    # 250 desired shares at 100.1 round to 200; 2020 duty is ceil(20.02)=21.
    notional = 200 * 100.1
    fee = 21 + notional * (0.00015 + 0.0000565 + 0.00002)
    assert result["equity"][-1] == pytest.approx(100000 - notional - fee + 20000)
    assert result["total_fees_hkd"] == pytest.approx(fee)
    assert result["orders"] == 1
