"""Offline tests for the private historical India routes."""

import hashlib
import io
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api import india_historical as history

TOKEN = "local-test-only-token-with-32-characters"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
DATA = (
    "symbol,trading_date,adjusted_close_inr,source,data_type\n"
    "DEMO.NS,2025-09-29,123.4500,Fixture,Historical adjusted close — not live\n"
    "DEMO.NS,2025-09-30,124.5,Fixture,Historical adjusted close — not live\n"
    "OTHER.NS,2025-09-30,45.00,Fixture,Historical adjusted close — not live\n"
).encode()


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("INDIA_HISTORICAL_ACCESS_TOKEN", TOKEN)
    monkeypatch.setattr(history, "BYTES", len(DATA))
    monkeypatch.setattr(history, "SHA256", hashlib.sha256(DATA).hexdigest())
    s3 = Mock()
    s3.get_object.side_effect = lambda **_: {"Body": io.BytesIO(DATA)}
    monkeypatch.setattr(history.boto3, "client", lambda *args, **kwargs: s3)
    app = FastAPI()
    app.include_router(history.router)
    history.load_prices.cache_clear()
    with TestClient(app) as client:
        yield client, s3
    history.load_prices.cache_clear()


def test_disabled_and_unauthenticated_paths_do_not_read_s3(setup, monkeypatch):
    client, s3 = setup
    assert client.get("/demo/india/symbols").status_code == 401
    assert client.get("/demo/india/prices?symbol=DEMO.NS").status_code == 401
    monkeypatch.delenv("INDIA_HISTORICAL_ACCESS_TOKEN")
    assert (
        client.get("/demo/india/prices?symbol=DEMO.NS", headers=AUTH).status_code == 404
    )
    assert client.get("/demo/india/raw.csv", headers=AUTH).status_code == 404
    s3.get_object.assert_not_called()


def test_filters_pagination_and_exact_csv_fields(setup):
    client, s3 = setup
    symbols = client.get("/demo/india/symbols", headers=AUTH)
    assert symbols.json() == {
        "label": "Historical Data — Not Live",
        "symbols": ["DEMO.NS", "OTHER.NS"],
    }
    assert symbols.headers["cache-control"] == "no-store"
    result = client.get(
        "/demo/india/prices?symbol=demo.ns&limit=1&offset=1", headers=AUTH
    ).json()
    assert result["total"] == 2 and result["currency"] == "INR"
    assert result["records"] == [
        {
            "symbol": "DEMO.NS",
            "trading_date": "2025-09-29",
            "adjusted_close_inr": "123.4500",
            "source": "Fixture",
            "data_type": "Historical adjusted close — not live",
        }
    ]
    filtered = client.get(
        "/demo/india/prices?symbol=DEMO.NS&start=2025-09-30&end=2025-09-30",
        headers=AUTH,
    )
    assert filtered.json()["total"] == 1
    assert filtered.json()["records"][0]["trading_date"] == "2025-09-30"
    assert filtered.headers["cache-control"] == "no-store"
    assert (
        client.get(
            "/demo/india/prices?symbol=DEMO.NS&limit=251", headers=AUTH
        ).status_code
        == 422
    )
    s3.get_object.assert_called_once_with(Bucket=history.BUCKET, Key=history.KEY)


def test_mismatched_object_fails_closed(setup, monkeypatch):
    client, _ = setup
    monkeypatch.setattr(history, "SHA256", "0" * 64)
    result = client.get("/demo/india/symbols", headers=AUTH)
    assert result.status_code == 503
    assert result.json() == {"detail": "Historical snapshot unavailable"}
