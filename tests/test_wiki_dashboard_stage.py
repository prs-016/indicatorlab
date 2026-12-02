"""Staging the Wikipedia view into the team dashboard (src/wiki_dashboard_stage.py): on a miniature page."""
import pytest

from src import wiki_dashboard_stage as wds

PAGE = f"""<html><head><style>
body {{}}
</style></head><body><header><div><nav>
{wds.NAV_STOCK}{wds.NAV_DATA}{wds.HEADER_END}{wds.HK_BUTTON_OFF}<main>
{wds.STRATEGY_LOG}</h2></div></div></section>
</main>
{wds.MAIN_SCRIPT}1;
{wds.VIEWS_OLD}
{wds.ROUTE_START}{wds.ROUTE_LAST}}}
</script></body></html>"""


def test_view_is_inserted_at_every_point():
    out = wds.insert_view(PAGE, "<section id=view-wiki></section>\n", ".wiki{}\n", "function renderWiki(t) {}\n",
                          {"INDICATORLAB_API": "https://api", "WIKI_TICKERS": {"AAPL": "Apple_Inc."}})
    assert '<a href="#wiki" data-view="wiki">Wikipedia</a>' in out
    assert '"data", "wiki"]' in out and 'if (v === "wiki") renderWiki(t);' in out
    assert out.index(".wiki{}") < out.index("</style>")
    assert out.index("<section id=view-wiki>") < out.index("</main>")
    # the view's script and its settings run before the page's main script, so route() can call renderWiki
    assert out.index('window.WIKI_TICKERS = {"AAPL": "Apple_Inc."};') < out.index("function renderWiki") \
        < out.index(wds.MAIN_SCRIPT)


def test_a_changed_page_fails_instead_of_staging_a_broken_copy():
    with pytest.raises(ValueError, match="dashboard page changed"):
        wds.insert_view(PAGE.replace(wds.VIEWS_OLD, 'const VIEWS = ["home"];'), "", "", "", {})


def test_stage_copies_the_snapshot_and_leaves_it_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(wds, "tickers", lambda: {"AAPL": "Apple_Inc."})
    monkeypatch.setattr(wds, "lookup_stocks", lambda: [{"t": "AAPL", "m": "us", "n": "Apple"}])
    snap, out = tmp_path / "snap", tmp_path / "out"
    (snap / "api").mkdir(parents=True)
    (snap / "index.html").write_text(PAGE)
    (snap / "api" / "now.json").write_text("{}")
    wds.stage(snap, out, api="https://api", edits="http://edits")
    assert (snap / "index.html").read_text() == PAGE
    merged = (out / "index.html").read_text()
    assert (out / "api" / "now.json").exists() and 'renderWiki(t)' in merged and "if (lookupRoute()) return;" in merged
    assert '"wiki", "about"]' in merged and "{{" not in merged
    # no HK data in the snapshot: his Hong Kong button stays off and no HK module is copied
    assert wds.HK_BUTTON_OFF in merged and not (out / "hk-assets").exists()


def test_india_pages_load_before_the_main_script_when_the_snapshot_has_india_data(tmp_path, monkeypatch):
    out = wds.insert_india_market(PAGE, "<section id=in-dashboard></section>\n", ".in{}\n", "function indiaRoute() {}\n")
    # before the main script: its first route() can already draw an India page
    assert out.index("function indiaRoute") < out.index(wds.MAIN_SCRIPT)
    assert out.index("<section id=in-dashboard>") < out.index("</main>") and out.index(".in{}") < out.index("</style>")
    monkeypatch.setattr(wds, "tickers", lambda: {"AAPL": "Apple_Inc."})
    monkeypatch.setattr(wds, "lookup_stocks", lambda: [{"t": "AAPL", "m": "us", "n": "Apple"}])
    snap = tmp_path / "snap"
    (snap / "api" / "in").mkdir(parents=True)
    (snap / "index.html").write_text(PAGE)
    assert 'id="in-dashboard"' in wds.stage(snap, tmp_path / "out", api="https://api", edits="http://e").read_text()
    (snap / "api" / "in").rmdir()
    assert 'id="in-dashboard"' not in wds.stage(snap, tmp_path / "out", api="https://api", edits="http://e").read_text()


def test_hong_kong_is_turned_on_when_the_snapshot_has_his_hk_data(tmp_path, monkeypatch):
    monkeypatch.setattr(wds, "tickers", lambda: {"AAPL": "Apple_Inc."})
    monkeypatch.setattr(wds, "lookup_stocks", lambda: [{"t": "AAPL", "m": "us", "n": "Apple"}])
    snap, out = tmp_path / "snap", tmp_path / "out"
    (snap / "api" / "hk").mkdir(parents=True)
    (snap / "index.html").write_text(PAGE)
    merged = wds.stage(snap, out, api="https://api", edits="http://edits").read_text()
    assert wds.HK_BUTTON_ON in merged and '<body data-hk-snapshot="true">' in merged
    # his module loads just before his main script, from the copied hk-assets/
    assert merged.index('<script src="hk-assets/hk-market.js">') < merged.index(wds.MAIN_SCRIPT)
    assert sorted(p.name for p in (out / "hk-assets").iterdir()) == sorted(wds.HK_FILES)
    with pytest.raises(ValueError, match="dashboard page changed"):
        wds.insert_hk(PAGE.replace(wds.HK_BUTTON_OFF, ""))


def test_search_goes_in_the_header_and_runs_before_the_router():
    out = wds.insert_lookup(PAGE, "<form id=lkSearch></form>\n", "<section id=view-lookup></section>\n", ".lk{}\n",
                            "function lookupRoute() {}\n", {"LOOKUP_RULE": {"ratio": 1.5}})
    assert out.index("</nav>") < out.index("<form id=lkSearch>") < out.index("</header>")
    assert "function route() {\n  if (lookupRoute()) return;" in out
    assert out.index("<section id=view-lookup>") < out.index("</main>") and out.index(".lk{}") < out.index("</style>")
    assert out.index('window.LOOKUP_RULE = {"ratio": 1.5};') < out.index("function lookupRoute") < out.index(wds.MAIN_SCRIPT)
    with pytest.raises(ValueError, match="dashboard page changed"):
        wds.insert_lookup(PAGE.replace(wds.ROUTE_START, "function go() {\n"), "", "", "", "", {})


def test_lookup_lists_and_rule_come_from_our_tables_and_config():
    stocks = wds.lookup_stocks()
    assert {"t": "NVDA", "m": "us", "n": "Nvidia"} in stocks
    assert any(s["t"] == "RELIANCE" and s["m"] == "in" for s in stocks)
    assert all(s["t"] and s["n"] for s in stocks)
    rule = wds.lookup_rule()
    assert rule["ratio"] == wds.config.spike_rule()["ratio"] and rule["cutoff"] == str(wds.config.holdout_start())


def test_about_page_gets_a_nav_link_and_a_route_and_fills_every_value_from_config():
    page = wds.insert_view(PAGE, "", "", "", {})
    out = wds.insert_about(page, "<section id=view-about></section>\n", ".ab{}\n")
    assert out.index(wds.NAV_DATA) < out.index('<a href="#about" data-view="about">About</a>') < out.index("</nav>")
    assert '"data", "wiki", "about"]' in out and out.index("<section id=view-about>") < out.index("</main>")
    with pytest.raises(ValueError, match="dashboard page changed"):
        wds.insert_about(PAGE, "", "")            # Wikipedia view not inserted yet: no "wiki" in VIEWS
    filled = wds.fill((wds.ABOUT / "view.html").read_text(), wds.about_values())
    assert "{{" not in filled and f"{wds.config.spike_rule()['ratio']:g}×" in filled
    with pytest.raises(KeyError):
        wds.fill("{{not_a_value}}", wds.about_values())


def test_strategy_upload_goes_above_the_strategy_log_with_its_script_last():
    out = wds.insert_strategy_upload(PAGE, "<section id=suPanel></section>\n", ".su{}\n", "/*su*/\n")
    assert out.index("<section id=suPanel>") < out.index(wds.STRATEGY_LOG)
    assert out.index(wds.MAIN_SCRIPT) < out.index("/*su*/") < out.index("</body>")
    with pytest.raises(ValueError):
        wds.insert_strategy_upload(PAGE.replace(wds.STRATEGY_LOG, ""), "", "", "")    # no strategy log on the page
