"""Explicit, offline-capable binding of the frozen WATM runner to N6."""

import csv
import hashlib
import json
import subprocess
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG_SHA256 = "abc08a02cbeeb23eadc5dbe393ed237819dbfd623e41883fe37cb4ba6a678e68"
_ENGINE_HASHES = {
    "india_equity.py": "635cf3cb3888e7d788e5c5b372d08a1a5d81ee68dfe6b596cf64f5710fa242d8",
    "base.py": "2751adbf6793c4237e3caad15aa99683d815c6d143ea4b84b43f6d9063eb7e91",
    "china_a.py": "0c18ebd6fb33ad59ef4ad5c49d54131a6a51787a41a0431b12e2bb4f95498e8d",
}

_B3_SHA256 = "da6c38fa900dc661491a88825c92e47f673119841d2befb0b6d6000c9bc510b5"
_B3_WORKER = """
import contextlib, json, sys
from datetime import date, time
sys.path.insert(0, sys.argv[1])
with contextlib.redirect_stdout(sys.stderr):
    import pandas as pd
    from backtest.cross_market_india import NSECalendar, inr_equity_to_usd
request = json.load(sys.stdin)
if request["operation"] == "calendar":
    overrides = {
        date.fromisoformat(day): tuple(
            (time.fromisoformat(start), time.fromisoformat(end))
            for start, end in intervals
        )
        for day, intervals in request["overrides"].items()
    }
    calendar = NSECalendar(request["start"], request["end"], overrides=overrides)
    output = [sessions[-1].closes_at.isoformat() for sessions in calendar.sessions.values()]
else:
    rates = pd.Series(request["rates"], index=pd.to_datetime(request["rate_at"], utc=True))
    dates = pd.to_datetime(request["dates"], utc=True)
    output = []
    for values in request["values"]:
        converted = inr_equity_to_usd(pd.Series(values, index=dates), rates)
        output.append([None if pd.isna(value) else value for value in converted])
print(json.dumps(output, allow_nan=False))
"""


def _b3(vibe_root, python_executable, **request):
    # Both repositories have a top-level src package. Use the same process
    # isolation approach as the original India fee and IC bindings.
    agent = Path(vibe_root).resolve() / "agent"
    module = agent / "backtest/cross_market_india.py"
    if hashlib.sha256(module.read_bytes()).hexdigest() != _B3_SHA256:
        raise ValueError("N6 requires the pinned Vibe B3 market layer")
    result = subprocess.run(
        [str(python_executable), "-I", "-B", "-c", _B3_WORKER, str(agent)],
        input=json.dumps(request, allow_nan=False),
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(result.stdout)


@dataclass(frozen=True)
class _Scope:
    symbols: tuple[str, ...]
    train: tuple[str, str]
    test: tuple[str, str]
    cutoff: pd.Timestamp
    digest: str


active_n6 = ContextVar("active_india_n6", default=None)


@contextmanager
def _activate(scope):
    # Shared inner kernels keep their original signatures and use Week 3
    # bounds outside this call. Reset even on exceptions and keep tasks isolated.
    token = active_n6.set(scope)
    try:
        yield
    finally:
        active_n6.reset(token)


class N6Runner:
    """Use the exact PR #19 configuration with caller-supplied, reviewed inputs."""

    def __init__(self, config_path: Path):
        raw = Path(config_path).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != _CONFIG_SHA256:
            raise ValueError("Expected the frozen N6 evaluation configuration")
        config = json.loads(raw)
        for spec in (config["source_files"]["rules"], config["universe"]["roster"]):
            if (
                hashlib.sha256((_ROOT / spec["path"]).read_bytes()).hexdigest()
                != spec["sha256"]
            ):
                raise ValueError("N6 frozen input checksum mismatch")
        with (_ROOT / config["universe"]["roster"]["path"]).open(
            encoding="utf-8", newline=""
        ) as stream:
            symbols = tuple(
                row["symbol"] + config["universe"]["symbol_suffix"]
                for row in csv.DictReader(stream)
            )
        if len(symbols) != 100 or len(set(symbols)) != 100:
            raise ValueError("Expected 100 unique NIFTY symbols")
        train = tuple(config["splits"]["train"])
        test = tuple(config["splits"]["test"])
        self._scope = _Scope(
            symbols,
            train,
            test,
            pd.Timestamp(test[1], tz="UTC") + pd.Timedelta(days=1),
            digest,
        )

    @property
    def symbols(self) -> tuple[str, ...]:
        return self._scope.symbols

    def cost_engine(self, vibe_root: Path, **kwargs):
        """Open the existing isolated India fee binding with the pinned defaults."""
        from src.india_week3_costs import OriginalIndiaCosts

        directory = Path(vibe_root) / "agent/backtest/engines"
        for filename, expected in _ENGINE_HASHES.items():
            if (
                hashlib.sha256((directory / filename).read_bytes()).hexdigest()
                != expected
            ):
                raise ValueError("N6 requires the pinned Vibe India cost sources")
        return OriginalIndiaCosts(vibe_root, {}, **kwargs)

    def prepare(self, bars, benchmark_bars, wiki, *, calendar):
        """Prepare original WATM snapshots on the caller's B3 NSE close grid."""
        from src.india_week3_wiki_strategies import prepare_wiki_snapshots

        self._validate_calendar(benchmark_bars.index, calendar)
        with _activate(self._scope):
            return prepare_wiki_snapshots("IN", bars, benchmark_bars, wiki)

    def build(self, *, split, calendar, **arguments):
        """Run the same frozen WATM builder with explicitly supplied capital."""
        from src.india_week3_wiki_strategies import build_wiki_orders

        self._validate_costs(arguments.get("india_engine"))
        self._validate_calendar(arguments["close"].index, calendar)
        with _activate(self._scope):
            return build_wiki_orders("WATM_v1_2", "IN", split, **arguments)

    def ablations(self, *, split, calendar, arguments, trial_prefix):
        from src.india_week3_wiki_strategies import run_wiki_ablations

        self._validate_costs(arguments.get("india_engine"))
        self._validate_calendar(arguments["close"].index, calendar)
        with _activate(self._scope):
            return run_wiki_ablations(
                strategy="WATM_v1_2",
                arguments={**arguments, "market": "IN", "split": split},
                trial_prefix=trial_prefix,
            )

    def evaluate(self, run, *, split, **arguments):
        from src.india_week3_wiki_strategies import evaluate_wiki_run

        if run["settings"].get("n6_config_sha256") != self._scope.digest:
            raise ValueError("Expected a run built with the frozen N6 configuration")
        self._validate_costs(arguments.get("india_engine"))
        with _activate(self._scope):
            return evaluate_wiki_run(run, market="IN", split=split, **arguments)

    def session_closes(
        self,
        vibe_root: Path,
        start: str,
        end: str,
        *,
        overrides=None,
        python_executable=sys.executable,
    ) -> pd.DatetimeIndex:
        """Read B3's offline calendar with optional reviewed dated time overrides."""
        values = _b3(
            vibe_root,
            python_executable,
            operation="calendar",
            start=start,
            end=end,
            overrides=overrides or {},
        )
        return pd.DatetimeIndex(pd.to_datetime(values, utc=True))

    def usd_values(
        self,
        equity: pd.Series,
        benchmark: pd.Series,
        rates: pd.Series,
        *,
        vibe_root: Path,
        python_executable=sys.executable,
    ) -> tuple[pd.Series, pd.Series]:
        """Translate existing INR marks using B3's availability-aligned FX."""
        if not equity.index.equals(benchmark.index):
            raise ValueError("N6 equity and benchmark valuation dates differ")
        if equity.index.tz is None or rates.index.tz is None:
            raise ValueError("N6 valuation and FX timestamps must be timezone-aware")
        values = _b3(
            vibe_root,
            python_executable,
            operation="fx",
            dates=[value.isoformat() for value in equity.index],
            rate_at=[value.isoformat() for value in rates.index],
            rates=rates.to_list(),
            values=[equity.to_list(), benchmark.to_list()],
        )
        if any(value is None for series in values for value in series):
            raise ValueError("Missing available INR/USD rates for N6 valuation")
        return pd.Series(values[0], index=equity.index), pd.Series(
            values[1], index=benchmark.index
        )

    @staticmethod
    def _validate_costs(engine):
        provenance = getattr(engine, "provenance", {}) or {}
        expected = {
            f"backtest/engines/{name}": digest
            for name, digest in _ENGINE_HASHES.items()
        }
        if (
            provenance.get("config") != {}
            or provenance.get("source_sha256") != expected
        ):
            raise ValueError(
                "N6 requires the pinned India cost engine with no overrides"
            )

    @staticmethod
    def _validate_calendar(index, calendar):
        # The B3 calendar supplies real session boundaries, including dated
        # overrides. Daily research bars use the last close of a local session.
        for at in index:
            timestamp = pd.Timestamp(at)
            if pd.isna(timestamp) or timestamp.tzinfo is None:
                raise ValueError("N6 requires timezone-aware NSE closes")
            if timestamp not in calendar:
                raise ValueError("N6 bar does not match a reviewed NSE close")
