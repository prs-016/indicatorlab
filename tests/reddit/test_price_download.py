"""Yahoo price download: a symbol that comes back empty is retried, and never written as empty."""
import sys
import types

import numpy as np
import pandas as pd
import pytest

from src.reddit import market_data as md

DAYS = pd.date_range("2026-11-02", periods=3)


def _fake_yf(monkeypatch, empty_on):
    """yfinance stand-in: returns closes, leaving the symbols in empty_on(call, symbols) all NaN."""
    calls = []

    def download(symbols, **kw):
        calls.append((list(symbols), kw["threads"]))
        close = pd.DataFrame({s: [1.0, 2.0, 3.0] for s in symbols}, index=DAYS)
        for s in empty_on(len(calls), symbols):
            close[s] = np.nan
        return pd.concat({"Close": close}, axis=1)
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(download=download))
    return calls


def test_an_empty_symbol_is_retried_alone(monkeypatch):
    calls = _fake_yf(monkeypatch, lambda n, syms: ["NVDA"] if n == 1 else [])
    raw = md._download_closes(["AAPL", "NVDA", "SPY"])
    assert raw["NVDA"].tolist() == [1.0, 2.0, 3.0]
    assert calls == [(["AAPL", "NVDA", "SPY"], False), (["NVDA"], False)]


def test_a_symbol_still_empty_raises_and_keeps_the_old_file(monkeypatch, tmp_path):
    _fake_yf(monkeypatch, lambda n, syms: ["NVDA"] if "NVDA" in syms else [])
    monkeypatch.setattr(md, "prices_path", lambda market: tmp_path / "daily_close_US.csv")
    (tmp_path / "daily_close_US.csv").write_text("date,AAPL\n2026-10-30,1.0\n")
    monkeypatch.setattr(md.config, "tickers", lambda market: ["AAPL", "NVDA"])
    monkeypatch.setattr(md.config, "benchmark", lambda market: "SPY")
    with pytest.raises(RuntimeError, match="NVDA"):
        md.load_daily_close("US", refresh=True)
    assert (tmp_path / "daily_close_US.csv").read_text() == "date,AAPL\n2026-10-30,1.0\n"
