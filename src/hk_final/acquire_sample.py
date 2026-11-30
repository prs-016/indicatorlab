"""Read-only sample acquisition using Vibe's existing Yahoo loader.

Run as a file with an explicit Vibe agent path and ignored/private output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

SYMBOLS = (
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "ITC.NS",
    "HINDUNILVR.NS",
    "LT.NS",
    "MARUTI.NS",
    "SUNPHARMA.NS",
    "INR=X",
)


def main() -> None:
    """Acquire the bounded ten-name NSE sample and FX without NSE scraping."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vibe-agent", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.vibe_agent.resolve()))
    from backtest.loaders.yfinance_loader import DataLoader

    frames = DataLoader().fetch(
        list(SYMBOLS), "2015-01-01", "2026-10-31", interval="1D"
    )
    manifest = {
        "retrieved_at": datetime.now(UTC).isoformat(),
        "source": "Vibe backtest.loaders.yfinance_loader.DataLoader",
        "requested": SYMBOLS,
        "start": "2015-01-01",
        "end": "2026-10-31",
        "price_basis": "Vibe auto_adjust=True; retrieval-time vintage; raw volume; not historical first releases",
        "universe": "ten-name illustrative NSE cohort, not full historical NIFTY 100 membership",
        "frames": {},
    }
    for symbol, frame in frames.items():
        path = args.output / (symbol + ".parquet")
        frame.to_parquet(path)
        manifest["frames"][symbol] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "rows": len(frame),
            "first": str(frame.index.min()),
            "last": str(frame.index.max()),
            "attributes": frame.attrs,
        }
    manifest["missing"] = sorted(set(SYMBOLS) - set(frames))
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, default=str) + "\n"
    )
    print(json.dumps({"retrieved": len(frames), "missing": manifest["missing"]}))


if __name__ == "__main__":
    main()
