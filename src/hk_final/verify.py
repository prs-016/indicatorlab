"""Verify published hashes and USD accounting without running a strategy."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


def verify(root: Path) -> dict:
    """Check derived exports for tampering and self-financing USD identities.

    Args:
        root: Repository containing the reviewed results folders.

    Returns:
        Hash count and maximum USD reconciliation error per saved sample.
    """
    root = root.resolve()
    manifest = json.loads(
        (root / "results/final/hk/publication_manifest.json").read_text()
    )
    for name, expected in manifest["files"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root) or path.suffix == ".npz":
            raise ValueError("Manifest must contain only public repository artifacts")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Published artifact hash mismatch: {name}")
    reports = {}
    for directory in ("results/final/cross_market", "results/cross_market/b6_demo"):
        target = root / directory
        metrics = json.loads((target / "metrics.json").read_text())
        equity = pd.read_csv(target / "equity_curve.csv")
        sleeves = equity[[f"{m}_usd" for m in ("us", "in", "hk")]].sum(axis=1)
        residual = equity.equity_usd - equity.reserve_usd - sleeves
        contributions = equity[[f"{m}_contribution" for m in ("us", "in", "hk")]].sum(
            axis=1
        )
        # Both archived samples were funded with exactly one million USD.
        initial = 1_000_000.0
        if not np.isfinite(equity.select_dtypes("number").to_numpy()).all():
            raise ValueError(f"Nonfinite accounting value: {directory}")
        if not np.allclose(residual, 0, atol=1e-6, rtol=0):
            raise ValueError(f"Sleeve and reserve reconciliation failed: {directory}")
        if not np.allclose(
            contributions, equity.equity_usd / initial - 1, atol=1e-9, rtol=0
        ):
            raise ValueError(f"Cash-flow-adjusted contributions failed: {directory}")
        if not np.isclose(
            equity.equity_usd.iloc[-1] / initial - 1,
            metrics["return"],
            atol=1e-9,
            rtol=0,
        ):
            raise ValueError(f"Reported return failed: {directory}")
        reports[directory] = {
            "rows": len(equity),
            "maximum_usd_residual": float(residual.abs().max()),
        }
    return {"verified_artifacts": len(manifest["files"]), "accounting": reports}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    print(json.dumps(verify(parser.parse_args().root), indent=2))
