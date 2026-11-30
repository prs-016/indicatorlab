"""N2 read-only quote lookup. Importing this module performs no provider or AWS I/O."""

import math
import os
import time
from datetime import UTC, datetime
from datetime import time as local_time
from functools import cache
from pathlib import Path

from src.live.india import REGION, TABLE, SessionCalendar, _aware
from src.live.india_app import aws_client_factory
from src.live.yahoo import YahooQuoteProvider
from src.markets.india_symbols import nifty100_symbols, normalize_in

_CACHE_SECONDS = 60
_DEFAULT_CALENDAR = (
    Path(__file__).resolve().parents[2]
    / "infra/india_live/validation/nse-sessions-2026-year-end.json"
)


class QuoteUnavailable(LookupError):
    """A known symbol has no usable quote from its configured source."""


@cache
def _dynamo():
    return aws_client_factory(REGION)("dynamodb")


def _latest(symbol):
    from boto3.dynamodb.types import TypeDeserializer

    item = (
        _dynamo()
        .get_item(TableName=TABLE, Key={"symbol": {"S": symbol}}, ConsistentRead=True)
        .get("Item")
    )
    if item is None:
        return None
    deserialize = TypeDeserializer().deserialize
    return {field: deserialize(value) for field, value in item.items()}


@cache
def _on_demand_provider():
    return YahooQuoteProvider()


def _on_demand(symbol):
    return _on_demand_provider().fetch((symbol,)).get(symbol)


@cache
def _calendar(path):
    calendar = SessionCalendar.from_file(path)
    if path == _DEFAULT_CALENDAR:
        # N2 displays the guide's market-wide 15:30 boundary. The collector's
        # earlier shared continuous-trading cutoff does not close the market.
        for day, intervals in calendar.sessions.items():
            if intervals == ((local_time(9, 15), local_time(15, 15)),):
                calendar.sessions[day] = ((local_time(9, 15), local_time(15, 30)),)
    return calendar


class IndiaQuoteReader:
    """Read a single quote and cache its original observation for 60 seconds."""

    def __init__(
        self,
        calendar,
        *,
        resolve=normalize_in,
        latest=_latest,
        on_demand=_on_demand,
        clock=lambda: datetime.now(UTC),
        monotonic=time.monotonic,
    ):
        self.calendar = calendar
        self.resolve = resolve
        self.latest = latest
        self.on_demand = on_demand
        self.clock = clock
        self.monotonic = monotonic
        self.quotes = {}
        self.aliases = {}

    def get_quote(self, symbol):
        now = _aware(self.clock())
        self.calendar.is_open(now)  # Check coverage before any lookup or read.
        key = (
            symbol.strip().removeprefix("$").upper() if isinstance(symbol, str) else ""
        )
        tick = self.monotonic()
        resolved = self.aliases.get(key, key)
        cached = self.quotes.get(resolved)
        if cached is None or tick - cached[0] >= _CACHE_SECONDS:
            resolved = self.resolve(key)
            cached = self.quotes.get(resolved)
            if cached is None or tick - cached[0] >= _CACHE_SECONDS:
                read = self.latest if resolved in nifty100_symbols() else self.on_demand
                row = read(resolved)
                now = _aware(self.clock())
                if isinstance(row, Exception):
                    raise row
                try:
                    if row is None or row["symbol"] != resolved:
                        raise ValueError
                    stamp = _aware(row["ts_exchange"])
                    if isinstance(row["price"], bool) or isinstance(
                        row["change_pct"], bool
                    ):
                        raise TypeError
                    price, change = float(row["price"]), float(row["change_pct"])
                    if not (
                        math.isfinite(price) and price > 0 and math.isfinite(change)
                    ):
                        raise ValueError
                    if stamp > now:
                        raise ValueError
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise QuoteUnavailable(f"No usable quote for {resolved}") from None
                cached = (self.monotonic(), stamp, price, change)
                self.quotes[resolved] = cached
            self.aliases[key] = resolved
        _, stamp, price, change = cached
        delay = max(0, int((now - stamp).total_seconds()))
        market_open = self.calendar.is_open(now)
        if not market_open:
            label = "market closed"
        elif delay < 60:
            label = "live"
        else:
            label = f"delayed ~{delay // 60} min"
        return {
            "symbol": resolved,
            "price": price,
            "change_pct": change,
            "as_of": stamp.isoformat(),
            "delay_seconds": delay,
            "label": label,
            "market_open": market_open,
        }


@cache
def _reader(path):
    return IndiaQuoteReader(_calendar(path))


def get_quote(symbol, market="in"):
    """Return an India quote in the shared Final Week N2 schema."""
    if market != "in":
        raise ValueError(f"Unsupported on-demand quote market: {market!r}")
    path = Path(os.environ.get("INDIA_QUOTE_CALENDAR", str(_DEFAULT_CALENDAR)))
    return _reader(path).get_quote(symbol)
