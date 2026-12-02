"""Stage the team dashboard with the Wikipedia view (US, India, HK tabs) and the any-stock search, without touching Joshua's
page or his site.

Joshua's dashboard (frontend/reddit_dashboard/index.html, hosted from S3 + CloudFront) stays as it is.
This copies a snapshot of his hosted site (`build/team_dashboard_snapshot/`, downloaded read-only from his
bucket) to `build/team_dashboard_staging/`, then inserts the view kept in frontend/wikipedia_view/:
a nav link, the section, its styles and script, and the router lines. Then the any-stock search from
frontend/stock_lookup/: a search form in the header of every page, the stock view at
#stock/{market}/{ticker}[/{week}], and one line at the top of his route() that hands those hashes to it
(his own #stock/{TICKER}/{week} keeps working). Then the About page from frontend/about/ (#about), its
{{name}} placeholders filled from config.yaml. Last, the "Compare your own strategy" panel from
frontend/strategy_upload/ on his Strategies page. (Jamal's India history view is already part of his hosted
page.) Every insertion point must be found exactly once, so a change to his page fails here instead of
shipping a broken copy.

    aws s3 cp s3://<his site bucket> build/team_dashboard_snapshot --recursive    # once, read-only
    # his Hong Kong pages (optional): his HK data writer, reading the shared bucket (docs/hk_static_export.md)
    .venv/bin/python -c "from pathlib import Path; from src.hk_dashboard.snapshot import SnapshotData; \
SnapshotData('s3://indicatorlab-data').write(Path('build/team_dashboard_snapshot'))"
    # India versions of his pages (optional): api/in/ from the same shared bucket
    .venv/bin/python -m src.india_dashboard_snapshot build/team_dashboard_snapshot
    .venv/bin/python -m src.wiki_dashboard_stage [--api http://127.0.0.1:8000]
    .venv/bin/python -m src.wiki_recent_edits serve      # the edit-sentiment search, port 8766
    .venv/bin/python -m http.server 5173 -d build/team_dashboard_staging --bind 127.0.0.1
"""
import argparse
import json
import re
import shutil
from datetime import timedelta
from pathlib import Path

import pandas as pd

from src import config
from src.markets.india_symbols import india_names
from src.wiki_daily import map_titles
from src.wiki_pipeline import ROOT

SNAPSHOT = ROOT / "build" / "team_dashboard_snapshot"
STAGING = ROOT / "build" / "team_dashboard_staging"
VIEW = ROOT / "frontend" / "wikipedia_view"
LOOKUP = ROOT / "frontend" / "stock_lookup"
ABOUT = ROOT / "frontend" / "about"
STRATEGY_UPLOAD = ROOT / "frontend" / "strategy_upload"
# the API Lambda's Function URL (infra/README.md) and the local edit-sentiment service
API_URL = "https://emg4blveountmyr2ghpbxibrpe0zaehq.lambda-url.us-east-2.on.aws"
EDITS_URL = "http://127.0.0.1:8766"

VIEWS_OLD = 'const VIEWS = ["home", "now", "stock", "spikes", "strategies", "data"];'
NAV_STOCK = '      <a href="#stock" data-view="stock">Stock</a>\n'
ROUTE_LAST = '  if (v === "data") loadStatus();\n'
MAIN_SCRIPT = "<script>\nconst $ = "
HEADER_END = "    </nav>\n  </div>\n</header>"
ROUTE_START = "function route() {\n"
NAV_DATA = '      <a href="#data" data-view="data">Data status</a>\n'
VIEWS_WIKI = '"data", "wiki"]'     # VIEWS after insert_view
NAV_ABOUT = '      <a href="#about" data-view="about">About</a>\n'    # added by insert_about
STRATEGY_LOG = '    <section class="panel">\n      <div class="panel-head"><div><h2>Strategy log</h2>'
# his exporter's US-only page vs. its --hk-root-uri page (src/reddit/dashboard_export.static_page)
HK_BUTTON_OFF = '<button type="button" disabled title="Hong Kong requires the live dashboard server">Hong Kong</button>'
HK_BUTTON_ON = '<button type="button" id="market-hk" aria-pressed="false">Hong Kong</button>'
HK_ASSETS = ROOT / "frontend" / "reddit_dashboard"
HK_FILES = ("hk-market.js", "hk-market.css")
INDIA_MARKET = ROOT / "frontend" / "india_market"


def tickers() -> dict[str, str]:
    """Ticker -> English article title of the US Wikipedia universe (the first, for multi-article stocks)."""
    return {t: next(title for lang, title in arts if lang == "en") for t, arts in map_titles("US").items()}


def insert_view(page: str, html: str, css: str, js: str, config: dict) -> str:
    """Joshua's page with the Wikipedia view inserted; raises ValueError if an insertion point moved."""
    setup = "".join(f"window.{k} = {json.dumps(v)};\n" for k, v in config.items())
    edits = [
        (NAV_STOCK, NAV_STOCK + '      <a href="#wiki" data-view="wiki">Wikipedia</a>\n'),
        (VIEWS_OLD, VIEWS_OLD.replace('"data"]', '"data", "wiki"]')),
        (ROUTE_LAST, ROUTE_LAST + '  if (v === "wiki") renderWiki(t);\n'),
        ("</style>", css + "</style>"),
        ("</main>", html + "</main>"),
        (MAIN_SCRIPT, f"<script>\n{setup}{js}</script>\n" + MAIN_SCRIPT),
    ]
    for old, new in edits:
        if page.count(old) != 1:
            raise ValueError(f"dashboard page changed: expected {old.strip()[:60]!r} exactly once")
        page = page.replace(old, new)
    return page


def lookup_stocks() -> list[dict]:
    """Autocomplete list for the search bar: [{"t", "m", "n"}] of our tracked US, India and HK stocks."""
    sp = pd.read_csv(ROOT / "config" / "us_sp500_wiki_titles.csv", dtype=str, keep_default_na=False)
    out = [{"t": t, "m": "us", "n": n} for t, n in zip(sp["ticker"], sp["name"])]
    out += [{"t": t.removesuffix(".NS"), "m": "in", "n": row["name"]} for t, row in india_names().items()]
    out += [{"t": t.removesuffix(".HK"), "m": "hk", "n": dict(arts).get("en", t).replace("_", " ")}
            for t, arts in map_titles("HK").items()]
    return out


def lookup_rule() -> dict:
    """The spike rule and research cutoff the stock view describes (config.yaml `spike`, `holdout_start`)."""
    rule, cutoff = config.spike_rule(), config.holdout_start()
    return {"ratio": rule["ratio"], "baseline_weeks": rule["baseline_weeks"],
            "min": {"reddit": rule["min_weekly_mentions"], "wikipedia": rule["min_weekly_views"],
                    "wiki_hi": rule["min_weekly_views"], "wiki_zh": rule["min_weekly_views"]},
            "cutoff": str(cutoff), "last_research_day": str(cutoff - timedelta(days=1))}


def insert_lookup(page: str, search: str, html: str, css: str, js: str, config: dict) -> str:
    """The page with the any-stock search inserted; raises ValueError if an insertion point moved."""
    setup = "".join(f"window.{k} = {json.dumps(v, ensure_ascii=False)};\n" for k, v in config.items())
    edits = [
        (HEADER_END, HEADER_END.replace("  </div>\n</header>", search + "  </div>\n</header>")),
        (ROUTE_START, ROUTE_START + "  if (lookupRoute()) return;     // #stock/{market}/{ticker}: the any-stock search\n"),
        ("</style>", css + "</style>"),
        ("</main>", html + "</main>"),
        (MAIN_SCRIPT, f"<script>\n{setup}{js}</script>\n" + MAIN_SCRIPT),
    ]
    for old, new in edits:
        if page.count(old) != 1:
            raise ValueError(f"dashboard page changed: expected {old.strip()[:60]!r} exactly once")
        page = page.replace(old, new)
    return page


def about_values() -> dict[str, str]:
    """The About page's {{name}} values: the spike rule, research cutoff and train/test split (config.yaml)."""
    rule, cutoff = config.spike_rule(), config.holdout_start()
    (train_start, train_end), (test_start, test_end) = (config.load()["strategy"]["split"][k] for k in ("train", "test"))
    return {"ratio": f"{rule['ratio']:g}", "baseline_weeks": str(rule["baseline_weeks"]), "rz": f"{rule['rz_threshold']:g}",
            "min_reddit": str(rule["min_weekly_mentions"]), "min_views": f"{rule['min_weekly_views']:,}",
            "last_research_day": f"{cutoff - timedelta(days=1):%b %-d, %Y}",
            "train_start": f"{train_start:%b %Y}", "train_end": f"{train_end:%b %Y}",
            "test_start": f"{test_start:%b %Y}", "test_end": f"{test_end:%b %Y}"}


def fill(template: str, values: dict[str, str]) -> str:
    """`template` with every {{name}} replaced; raises KeyError if one has no value."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


def insert_about(page: str, html: str, css: str) -> str:
    """The page with the About view and its nav link; raises ValueError if an insertion point moved."""
    edits = [
        (NAV_DATA, NAV_DATA + NAV_ABOUT),
        (VIEWS_WIKI, VIEWS_WIKI.replace('"wiki"]', '"wiki", "about"]')),
        ("</style>", css + "</style>"),
        ("</main>", html + "</main>"),
    ]
    for old, new in edits:
        if page.count(old) != 1:
            raise ValueError(f"dashboard page changed: expected {old.strip()[:60]!r} exactly once")
        page = page.replace(old, new)
    return page


def insert_strategy_upload(page: str, html: str, css: str, js: str) -> str:
    """The page with the upload panel above Joshua's strategy log and its script after his main one (it wraps
    his chart functions); raises ValueError if an insertion point moved."""
    edits = [
        (STRATEGY_LOG, html + STRATEGY_LOG),
        ("</style>", css + "</style>"),
        ("</body>", f"<script>\n{js}</script>\n</body>"),
    ]
    for old, new in edits:
        if page.count(old) != 1:
            raise ValueError(f"dashboard page changed: expected {old.strip()[:60]!r} exactly once")
        page = page.replace(old, new)
    return page


def insert_hk(page: str) -> str:
    """The page with Joshua's Hong Kong pages turned on, as his exporter does with --hk-root-uri: the HK
    button, the snapshot flag and his hk-assets/ module; raises ValueError if an insertion point moved."""
    edits = [
        (HK_BUTTON_OFF, HK_BUTTON_ON),
        ("<body>", '<body data-hk-snapshot="true">'),
        (MAIN_SCRIPT, '<link rel="stylesheet" href="hk-assets/hk-market.css">\n'
                      '<script src="hk-assets/hk-market.js"></script>\n' + MAIN_SCRIPT),
    ]
    for old, new in edits:
        if page.count(old) != 1:
            raise ValueError(f"dashboard page changed: expected {old.strip()[:60]!r} exactly once")
        page = page.replace(old, new)
    return page


def insert_india_market(page: str, html: str, css: str, js: str) -> str:
    """The page with the India versions of its main pages (?market=in): their section, styles, and script before
    the main one (its first route() draws them); raises ValueError if an insertion point moved."""
    edits = [
        ("</style>", css + "</style>"),
        ("</main>", html + "</main>"),
        (MAIN_SCRIPT, f"<script>\n{js}</script>\n" + MAIN_SCRIPT),
    ]
    for old, new in edits:
        if page.count(old) != 1:
            raise ValueError(f"dashboard page changed: expected {old.strip()[:60]!r} exactly once")
        page = page.replace(old, new)
    return page


def stage(snapshot: Path = SNAPSHOT, out: Path = STAGING, api: str = API_URL, edits: str = EDITS_URL) -> Path:
    """Copy `snapshot` to `out` (replacing it) and write the merged index.html there; returns its path.
    Hong Kong and the India pages are turned on only when the snapshot holds their data (api/hk/, api/in/;
    see the module docstring)."""
    page = (snapshot / "index.html").read_text()
    merged = insert_view(page, (VIEW / "view.html").read_text(), (VIEW / "view.css").read_text(),
                         (VIEW / "view.js").read_text(),
                         {"INDICATORLAB_API": api, "WIKI_EDITS_API": edits, "WIKI_TICKERS": tickers()})
    merged = insert_lookup(merged, (LOOKUP / "search.html").read_text(), (LOOKUP / "view.html").read_text(),
                           (LOOKUP / "view.css").read_text(), (LOOKUP / "view.js").read_text(),
                           {"LOOKUP_STOCKS": lookup_stocks(), "LOOKUP_RULE": lookup_rule()})
    merged = insert_about(merged, fill((ABOUT / "view.html").read_text(), about_values()),
                          (ABOUT / "view.css").read_text())
    merged = insert_strategy_upload(merged, *((STRATEGY_UPLOAD / f).read_text() for f in ("view.html", "view.css", "view.js")))
    if (snapshot / "api" / "in").is_dir():
        merged = insert_india_market(merged, *((INDIA_MARKET / f).read_text() for f in ("view.html", "view.css", "view.js")))
    hk = (snapshot / "api" / "hk").is_dir()
    if hk:
        merged = insert_hk(merged)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(snapshot, out)
    if hk:
        (out / "hk-assets").mkdir()
        for name in HK_FILES:
            shutil.copy2(HK_ASSETS / name, out / "hk-assets" / name)
    (out / "index.html").write_text(merged)
    return out / "index.html"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--api", default=API_URL, help="Indicator Lab API base URL")
    p.add_argument("--edits", default=EDITS_URL, help="edit-sentiment service URL")
    a = p.parse_args()
    print(f"wrote {stage(api=a.api, edits=a.edits)}")
