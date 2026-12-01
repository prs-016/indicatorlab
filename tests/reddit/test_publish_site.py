"""The hosted-dashboard publish step: inputs, upload with content types, stale-key cleanup, CDN refresh."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src import storage
from src.reddit import dashboard_export as de
from src.reddit import pipeline as pl
from src.reddit import settings

INDIA = "https://example.lambda-url.us-east-2.on.aws/"


class FakeS3:
    """Records uploads into a dict and serves list/delete over it, like one bucket."""

    def __init__(self, keys=()):
        self.objects = {k: {"ContentType": "old"} for k in keys}

    def upload_file(self, path, bucket, key, ExtraArgs):
        self.objects[key] = {"ContentType": ExtraArgs["ContentType"], "body": Path(path).read_bytes()}

    def get_paginator(self, name):
        objects = self.objects

        class Pages:
            def paginate(self, Bucket):
                return [{"Contents": [{"Key": k} for k in sorted(objects)]}]
        return Pages()

    def delete_objects(self, Bucket, Delete):
        for o in Delete["Objects"]:
            self.objects.pop(o["Key"])


class FakeCloudFront:
    def __init__(self):
        self.calls = []

    def create_invalidation(self, DistributionId, InvalidationBatch):
        self.calls.append((DistributionId, InvalidationBatch["Paths"]["Items"]))
        return {"Invalidation": {"Id": "I123"}}


def test_upload_sets_content_types_and_removes_stale_keys(tmp_path):
    site = tmp_path / "site"
    (site / "api").mkdir(parents=True)
    (site / "index.html").write_text("<html></html>")
    (site / "api/now.json").write_text("{}")
    s3 = FakeS3(keys=["api/old.json", "index.html"])
    out = pl.upload_site(site, "bucket", s3)
    assert out == {"uploaded": 2, "deleted": 1}
    assert set(s3.objects) == {"index.html", "api/now.json"}
    assert s3.objects["index.html"]["ContentType"] == "text/html; charset=utf-8"
    assert s3.objects["api/now.json"]["ContentType"] == "application/json; charset=utf-8"


def test_publish_is_off_without_a_dashboard_bucket(monkeypatch):
    monkeypatch.delenv(pl.DASHBOARD_BUCKET_ENV, raising=False)
    assert pl.publish_site("unused")["skipped"]


@pytest.fixture
def work(tmp_path, monkeypatch):
    """A fake S3 root with weekly outputs and laptop inputs, and a local work dir the export reads."""
    root, work = tmp_path / "s3", tmp_path / "work"
    monkeypatch.setattr(settings, "PROCESSED", work / "processed")
    monkeypatch.setattr(settings, "RESULTS", work / "results")
    monkeypatch.setattr(settings, "MANIFEST", work / "raw/manifest.csv")
    monkeypatch.setattr(pl, "SITE_OUT", work / "site")
    (root / pl.SITE_RECENT).mkdir(parents=True)
    (root / pl.SITE_RECENT / pl.RECENT_CSV).write_text("week\n2026-11-23\n")
    (root / "raw/reddit").mkdir(parents=True)
    (root / "raw/reddit/manifest.csv").write_text("subreddit,date,status\nstocks,2026-11-01,complete\n")
    inputs = root / pl.INPUTS
    (inputs / "processed").mkdir(parents=True)
    (inputs / "processed/attention_weekly_research.csv").write_text("week\n2016-06-06\n")
    (inputs / "results/reddit/charts").mkdir(parents=True)
    (inputs / "results/reddit/charts/a.png").write_bytes(b"png")
    (inputs / pl.LAPTOP_MANIFEST).write_text(
        "subreddit,date,status\nstocks,2016-06-01,complete\nstocks,2026-11-01,failed\n")
    from src.reddit import market_data
    monkeypatch.setattr(market_data, "write_weekly_prices", lambda refresh: pd.DataFrame())
    exported = {}
    monkeypatch.setattr(de, "export", lambda out, **kw: (exported.update(kw), out.mkdir(parents=True),
                                                         (out / "index.html").write_text("x")))
    monkeypatch.setattr(pl, "emit_metric", lambda *a, **k: None)
    monkeypatch.setenv(pl.DASHBOARD_BUCKET_ENV, "site-bucket")
    monkeypatch.setenv(pl.DISTRIBUTION_ENV, "E1")
    monkeypatch.delenv(pl.HK_EXPORT_ENV, raising=False)
    monkeypatch.setenv(pl.INDIA_API_ENV, INDIA)
    return root, work, exported


def test_daily_publish_pulls_inputs_builds_uploads_and_invalidates(work):
    root, local, exported = work
    s3, cf = FakeS3(keys=["stale.json"]), FakeCloudFront()
    out = pl.publish_site(str(root), s3=s3, cloudfront=cf)
    assert (local / "processed" / pl.RECENT_CSV).read_text().endswith("2026-11-23\n")
    assert (local / "processed/attention_weekly_research.csv").read_text().endswith("2016-06-06\n")
    assert (local / "results/charts/a.png").read_bytes() == b"png"
    manifest = (local / "raw/manifest.csv").read_text().splitlines()
    assert manifest[0] == "subreddit,date,status" and manifest.count("subreddit,date,status") == 1
    assert manifest[-1] == "stocks,2026-11-01,complete"          # the pipeline's row comes last, so it wins
    assert exported == {"hk_root_uri": None, "india_api_url": INDIA}
    assert set(s3.objects) == {"index.html"} and cf.calls == [("E1", ["/*"])]
    assert out["invalidation"] == "I123" and out["hong_kong"] is False and out["india_history"] is True


def test_hong_kong_is_built_only_when_its_uri_is_set(work, monkeypatch):
    root, _, exported = work
    monkeypatch.setenv(pl.HK_EXPORT_ENV, "s3://indicatorlab-data")
    out = pl.publish_site(str(root), s3=FakeS3(), cloudfront=FakeCloudFront())
    assert exported["hk_root_uri"] == "s3://indicatorlab-data" and out["hong_kong"] is True


def test_weekly_publish_keeps_the_runs_own_recent_table(work):
    root, local, _ = work
    (local / "processed").mkdir(parents=True)
    (local / "processed" / pl.RECENT_CSV).write_text("week\n2026-11-30\n")
    pl.publish_site(str(root), pipeline_local=True, s3=FakeS3(), cloudfront=FakeCloudFront())
    assert (local / "processed" / pl.RECENT_CSV).read_text().endswith("2026-11-30\n")


def test_a_price_download_failure_still_publishes(work, monkeypatch):
    root, _, _ = work
    from src.reddit import market_data

    def boom(refresh):
        raise OSError("yahoo down")
    monkeypatch.setattr(market_data, "write_weekly_prices", boom)
    assert pl.publish_site(str(root), s3=FakeS3(), cloudfront=FakeCloudFront())["uploaded"] == 1


def test_seed_dashboard_uploads_the_laptop_inputs(tmp_path, monkeypatch):
    root, local = tmp_path / "s3", tmp_path / "laptop"
    monkeypatch.setattr(settings, "PROCESSED", local / "processed")
    monkeypatch.setattr(settings, "RESULTS", local / "results")
    monkeypatch.setattr(settings, "MANIFEST", local / "raw/manifest.csv")
    (local / "processed").mkdir(parents=True)
    (local / "processed/attention_weekly_research.csv").write_text("week\n")
    (local / "results/tables").mkdir(parents=True)
    (local / "results/tables/t.csv").write_text("a\n")
    (local / "raw").mkdir()
    (local / "raw/manifest.csv").write_text("subreddit\n")
    assert pl.seed_dashboard(str(root))["files"] == 3
    assert storage.exists(root / pl.INPUTS / "results/reddit/tables/t.csv")
    assert storage.exists(root / pl.INPUTS / pl.LAPTOP_MANIFEST)


def test_page_gets_the_india_api_url_and_rejects_unsafe_values():
    page = de.static_page((settings.DASHBOARD / "index.html").read_text(), "now", india_api_url=INDIA)
    assert f'<meta name="india-historical-api" content="{INDIA.rstrip("/")}">' in page
    off = de.static_page((settings.DASHBOARD / "index.html").read_text(), "now")
    assert de.INDIA_META in off
    with pytest.raises(ValueError, match="plain https"):
        de.static_page((settings.DASHBOARD / "index.html").read_text(), "now",
                       india_api_url='https://x"><script>')


def test_weekly_reports_but_survives_a_site_failure(tmp_path, monkeypatch):
    from tests.reddit.test_pipeline import _stub_weekly_steps
    _stub_weekly_steps(monkeypatch)
    metrics = []
    monkeypatch.setattr(pl, "emit_metric", lambda name, value, mode: metrics.append(name))

    def boom(*a, **k):
        raise RuntimeError("upload failed")
    monkeypatch.setattr(pl, "publish_site", boom)
    out = pl.weekly(str(tmp_path), today=date(2026, 11, 30))
    assert "site" not in out and metrics == ["WeeklyRunSucceeded", "SitePublishFailed"]
