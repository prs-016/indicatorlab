"""Private India adjusted closes. The historical routes are disabled by default."""

import csv
import hashlib
import hmac
import io
import logging
import os
from datetime import date
from decimal import Decimal
from functools import lru_cache

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

BUCKET = "indicatorlab-data"
KEY = "demo/india/india_historical_adjusted_closes.csv"
REGION = "us-east-2"
BYTES = 22_059_258
SHA256 = "90b404ac0b887c6fddc36104b6b6dd131d6b9342cfd06c7e6d7519441eaa90d7"
LABEL = "Historical Data — Not Live"
FIELDS = ("symbol", "trading_date", "adjusted_close_inr", "source", "data_type")
LOG = logging.getLogger(__name__)
router = APIRouter(prefix="/demo/india", include_in_schema=False)


def require_access(response: Response, authorization: str = Header(default="")) -> None:
    """Require explicitly configured access before reading S3."""
    token = os.environ.get("INDIA_HISTORICAL_ACCESS_TOKEN", "")
    headers = {"Cache-Control": "no-store"}
    if len(token) < 32:
        raise HTTPException(404, "Historical demo unavailable", headers=headers)
    if not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Historical demo access required", headers=headers)
    response.headers.update(headers)


@lru_cache(maxsize=1)
def load_prices():
    """Read and verify the one private snapshot, then index records by ticker."""
    try:
        result = boto3.client("s3", region_name=REGION).get_object(
            Bucket=BUCKET, Key=KEY
        )
        with result["Body"] as stream:
            raw = stream.read(BYTES + 1)
        if len(raw) != BYTES or hashlib.sha256(raw).hexdigest() != SHA256:
            raise ValueError("Historical snapshot integrity check failed")
        reader = csv.DictReader(io.StringIO(raw.decode(), newline=""))
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected historical CSV header")
        by_symbol = {}
        for row in reader:
            if None in row or any(not row[key] for key in FIELDS):
                raise ValueError("Incomplete historical CSV row")
            day = date.fromisoformat(row["trading_date"])
            price = Decimal(row["adjusted_close_inr"])
            if not price.is_finite() or price <= 0:
                raise ValueError("Invalid adjusted close")
            by_symbol.setdefault(row["symbol"], []).append((day, row))
        for rows in by_symbol.values():
            rows.sort(key=lambda entry: entry[0], reverse=True)
        return by_symbol
    except (BotoCoreError, ClientError, ValueError, ArithmeticError) as error:
        LOG.warning("India historical snapshot unavailable (%s)", type(error).__name__)
        raise HTTPException(
            503,
            "Historical snapshot unavailable",
            headers={"Cache-Control": "no-store"},
        ) from None


@router.get("/symbols", dependencies=[Depends(require_access)])
def symbols():
    """List the snapshot tickers available to an authorized viewer."""
    return {"label": LABEL, "symbols": sorted(load_prices())}


@router.get("/prices", dependencies=[Depends(require_access)])
def prices(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    limit: int = Query(25, ge=1, le=250),
    offset: int = Query(0, ge=0),
):
    """Return a bounded page of exact decimal closes, most recent first."""
    if start and end and start > end:
        raise HTTPException(
            422,
            "Start date must precede or equal end date",
            headers={"Cache-Control": "no-store"},
        )
    matches = [
        row
        for day, row in load_prices().get(symbol.upper(), ())
        if (start is None or day >= start) and (end is None or day <= end)
    ]
    return {
        "label": LABEL,
        "currency": "INR",
        "total": len(matches),
        "records": matches[offset : offset + limit],
    }
