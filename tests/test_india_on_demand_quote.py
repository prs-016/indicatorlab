from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from src.live import quote
from src.live.india import CalendarCoverageError, SessionCalendar
from src.markets.errors import UnknownTicker


@pytest.fixture
def dependencies():
    return {
        "now": datetime(2026, 12, 24, 9, 59, 30, tzinfo=UTC),
        "tick": 0,
        "latest": Mock(),
        "on_demand": Mock(),
    }


@pytest.fixture
def reader(dependencies):
    calendar = SessionCalendar(
        {"2026-12-24": [("09:15", "15:30")], "2026-12-25": []},
        source="test",
    )
    return quote.IndiaQuoteReader(
        calendar,
        latest=dependencies["latest"],
        on_demand=dependencies["on_demand"],
        clock=lambda: dependencies["now"],
        monotonic=lambda: dependencies["tick"],
    )


def observation(symbol, stamp):
    return {
        "symbol": symbol,
        "ts_exchange": stamp.isoformat(),
        "ts_received": "2026-12-24T09:59:30+00:00",
        "price": 102.5,
        "change_pct": -0.25,
    }


def test_schema_cache_expiry_and_market_transition(reader, dependencies):
    stamp = dependencies["now"] - timedelta(seconds=10)
    latest = dependencies["latest"]
    latest.return_value = observation("RELIANCE.NS", stamp)
    assert reader.get_quote("reliance") == {
        "symbol": "RELIANCE.NS",
        "price": 102.5,
        "change_pct": -0.25,
        "as_of": stamp.isoformat(),
        "delay_seconds": 10,
        "label": "live",
        "market_open": True,
    }
    latest.assert_called_once_with("RELIANCE.NS")

    dependencies["tick"] = 30
    dependencies["now"] += timedelta(seconds=30)
    result = reader.get_quote("RELIANCE.NS")
    assert (result["label"], result["market_open"], result["delay_seconds"]) == (
        "market closed",
        False,
        40,
    )
    latest.assert_called_once()
    dependencies["tick"] = 60
    reader.get_quote("RELIANCE")
    assert latest.call_count == 2
    dependencies["on_demand"].assert_not_called()


def test_delay_uses_exchange_time_not_receipt(reader, dependencies):
    now = dependencies["now"]
    dependencies["latest"].return_value = observation(
        "RELIANCE.NS", now - timedelta(seconds=60)
    )
    delayed = reader.get_quote("RELIANCE")
    assert delayed["label"] == "delayed ~1 min"
    assert delayed["delay_seconds"] == 60
    assert delayed["market_open"] is True


def test_holiday_non_constituent_uses_existing_adapter(
    reader, dependencies, monkeypatch
):
    monkeypatch.setattr(
        "src.markets.india_symbols._history_exists", lambda symbol: True
    )
    stamp = dependencies["now"]
    dependencies["now"] += timedelta(days=1)
    dependencies["on_demand"].return_value = observation("TEST.NS", stamp)
    result = reader.get_quote("NSE:TEST")
    assert result["label"] == "market closed"
    assert not result["market_open"]
    assert result["as_of"] == stamp.isoformat()
    dependencies["on_demand"].assert_called_once_with("TEST.NS")
    dependencies["latest"].assert_not_called()


def test_unknown_symbol_has_no_quote_lookup(reader, dependencies, monkeypatch):
    monkeypatch.setattr(
        "src.markets.india_symbols._history_exists", lambda symbol: False
    )
    with pytest.raises(UnknownTicker):
        reader.get_quote("MISSING")
    dependencies["latest"].assert_not_called()
    dependencies["on_demand"].assert_not_called()


def test_missing_constituent_quote_never_falls_back(reader, dependencies):
    dependencies["latest"].return_value = None
    with pytest.raises(quote.QuoteUnavailable, match="RELIANCE.NS"):
        reader.get_quote("RELIANCE")
    dependencies["on_demand"].assert_not_called()


def test_unknown_calendar_day_fails_before_read(reader, dependencies):
    dependencies["now"] += timedelta(days=2)
    with pytest.raises(CalendarCoverageError):
        reader.get_quote("RELIANCE")
    dependencies["latest"].assert_not_called()
    dependencies["on_demand"].assert_not_called()


def test_default_calendar_keeps_n2_market_boundary():
    calendar = quote._calendar(quote._DEFAULT_CALENDAR)
    assert calendar.is_open(datetime(2026, 11, 30, 9, 50, tzinfo=UTC))
    assert not calendar.is_open(datetime(2026, 11, 30, 10, 0, tzinfo=UTC))
    assert not calendar.is_open(datetime(2026, 11, 24, 6, 0, tzinfo=UTC))


def test_public_entry_point_reads_existing_table(monkeypatch):
    client = Mock()
    client.get_item.return_value = {
        "Item": {
            "symbol": {"S": "RELIANCE.NS"},
            "ts_exchange": {"S": "2026-12-24T09:59:00+00:00"},
            "price": {"N": "102.5"},
            "change_pct": {"N": "-0.25"},
        }
    }
    monkeypatch.setattr(quote, "_dynamo", lambda: client)
    reader = quote.IndiaQuoteReader(
        quote._calendar(quote._DEFAULT_CALENDAR),
        clock=lambda: datetime(2026, 12, 24, 9, 59, 30, tzinfo=UTC),
    )
    monkeypatch.setattr(quote, "_reader", lambda path: reader)
    result = quote.get_quote("RELIANCE")
    assert result["price"] == 102.5 and result["label"] == "live"
    client.get_item.assert_called_once_with(
        TableName="indicatorlab-live-india",
        Key={"symbol": {"S": "RELIANCE.NS"}},
        ConsistentRead=True,
    )
