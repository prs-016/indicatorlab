"""Ticker lookup (src/resolve.py): every remote lookup mocked, no network."""
import pytest

from src import resolve as rs

WIKIDATA = {("RELIANCE", "in"): {"name": "Reliance Industries Limited", "label": "Reliance Industries",
                                 "aliases": [], "wiki": {"en": "Reliance_Industries", "hi": "रिलायंस_इंडस्ट्रीज़",
                                                         "zh": None}},
            ("0700", "hk"): {"name": "Tencent", "label": "Tencent", "aliases": [],
                             "wiki": {"en": "Tencent", "hi": None, "zh": "腾讯"}}}


@pytest.fixture
def offline(monkeypatch):
    calls = {"wikidata": [], "yf": []}
    monkeypatch.setattr(rs, "map_titles", lambda market: {})          # no India/HK maps in this test
    monkeypatch.setattr(rs, "_team_names", lambda market: {})
    monkeypatch.setattr(rs, "wikidata", lambda t, m: (calls["wikidata"].append((t, m)), WIKIDATA.get((t, m)))[1])
    monkeypatch.setattr(rs, "yf_info", lambda yf: (calls["yf"].append(yf), {
        "PLUG": {"name": "Plug Power Inc.", "short_name": "Plug Power", "has_history": True}}.get(
        yf, {"name": None, "short_name": None, "has_history": False}))[1])
    monkeypatch.setattr(rs, "wikipedia_search", lambda name: "Plug_Power" if "Plug" in name else None)
    monkeypatch.setattr(rs, "subreddit_active", lambda name: name in {"Nvidia", "Tencent"})
    return calls


def test_tracked_us_stock_comes_from_the_local_list_without_remote_calls(offline):
    s = rs.resolve("$nvda ", "us", use_cache=False)
    assert (s["ticker"], s["yf_symbol"], s["source"], s["tracked"]) == ("NVDA", "NVDA", "local_list", True)
    assert s["wiki"] == {"en": "Nvidia", "hi": None, "zh": None} and "$NVDA" in s["aliases"]
    assert s["subreddits"] == {"company": ["Nvidia"], "market": ["stocks", "investing", "wallstreetbets"]}
    assert offline == {"wikidata": [], "yf": []}


def test_brk_b_uses_a_dash_for_yfinance(offline):
    s = rs.resolve("BRK.B", "us", use_cache=False)
    assert (s["ticker"], s["yf_symbol"], s["source"]) == ("BRK.B", "BRK-B", "local_list")
    assert rs.normalize("brk-b", "us") == ("BRK.B", "BRK-B")


@pytest.fixture
def india(offline, monkeypatch):
    """Jamal's real India tables (local files); only his yfinance history check is mocked."""
    from src.markets import india_symbols
    monkeypatch.setattr(rs, "_team_names", lambda market: india_symbols.india_names() if market == "in" else {})
    monkeypatch.setattr(india_symbols, "_history_exists", {"RELIANCE.NS", "RELIANCE.BO", "SIEMENS.NS"}.__contains__)
    return offline


def test_reliance_spellings_resolve_to_the_same_tracked_stock(india):
    out = [rs.resolve(t, "in", use_cache=False) for t in ("RELIANCE", "reliance.ns", "RELIANCE.BO", "NSE:RELIANCE")]
    assert all(s == out[0] for s in out)
    s = out[0]
    assert (s["ticker"], s["yf_symbol"], s["short_name"], s["source"], s["tracked"]) == (
        "RELIANCE", "RELIANCE.NS", "Reliance", "local_list", True)
    assert s["wiki"]["en"] == "Reliance_Industries" and s["wiki"]["hi"] == "रिलायन्स_इण्डस्ट्रीज"
    assert "RIL" in s["aliases"] and s["subreddits"]["market"][0] == "IndianStockMarket"
    assert india["wikidata"] == []                     # a verified title needs no fallback


def test_india_stock_without_its_own_article_gets_the_approved_parent_labelled(india, monkeypatch):
    # Jamal's ledger, approved 2026-11-27: parent / group articles for 11 of the 12; never looked up on Wikidata
    monkeypatch.setattr(rs, "wikidata", lambda t, m: pytest.fail("an approved proxy needs no Wikidata lookup"))
    s = rs.resolve("SIEMENS", "in", use_cache=False)
    assert (s["name"], s["wiki"]["en"], s["wiki_proxy"], s["tracked"]) == ("Siemens Ltd.", "Siemens", {"en": "parent_proxy"}, True)
    abb = rs.resolve("ABB", "in", use_cache=False)
    assert (abb["wiki"]["en"], abb["wiki"]["hi"], abb["wiki_proxy"]) == ("ABB", None, {"en": "parent_proxy"})   # English only
    assert rs.resolve("BAJAJHLDNG", "in", use_cache=False)["wiki_proxy"] == {"en": "group_proxy"}
    assert rs.resolve("RELIANCE", "in", use_cache=False)["wiki_proxy"] == {}                  # its own article


def test_without_a_proxy_wikidata_must_name_the_listed_company_itself(india, monkeypatch):
    # SOLARINDS has no approved article; Wikidata may fill it only with the company's own listing
    monkeypatch.setattr(rs, "wikipedia_search", lambda name: pytest.fail("name search can land on the parent"))
    own = {"name": "Solar Industries India Limited", "label": "Solar Industries India Limited", "aliases": [],
           "wiki": {"en": "Solar_Industries_(test)", "hi": None, "zh": None}}
    monkeypatch.setitem(WIKIDATA, ("SOLARINDS", "in"), own)
    s = rs.resolve("SOLARINDS", "in", use_cache=False)
    assert (s["wiki"]["en"], s["wiki_proxy"]) == ("Solar_Industries_(test)", {})
    monkeypatch.setitem(WIKIDATA, ("SOLARINDS", "in"), {**own, "name": "Solar Defence and Aerospace Limited",
                                                         "label": "Solar Defence and Aerospace Limited"})
    assert rs.resolve("SOLARINDS", "in", use_cache=False)["wiki"]["en"] is None              # a subsidiary: rejected
    assert rs.same_company("Siemens Ltd.", "Siemens Limited") and not rs.same_company("ABB Group", "ABB India Ltd.")


def test_india_errors_are_the_shared_classes(india, monkeypatch):
    from src.markets import errors, india_symbols
    assert rs.UnknownTicker is errors.UnknownTicker
    with pytest.raises(rs.UnknownTicker):
        rs.resolve("NOTREAL", "in", use_cache=False)  # well formed, no price history
    def outage(symbol):
        raise errors.SymbolLookupUnavailable(symbol)
    monkeypatch.setattr(india_symbols, "_history_exists", outage)
    with pytest.raises(errors.SymbolLookupUnavailable):
        rs.resolve("NOTREAL", "in", use_cache=False)


def test_hk_codes_resolve_to_the_same_stock(offline):
    out = [rs.resolve(t, "hk", use_cache=False) for t in ("700", "0700", "00700", "0700.HK", "HKEX:0700")]
    assert all(s == out[0] for s in out)
    assert (out[0]["ticker"], out[0]["yf_symbol"], out[0]["wiki"]["zh"]) == ("0700", "0700.HK", "腾讯")


def test_apple_is_flagged_ambiguous_and_gets_no_company_subreddit(offline, monkeypatch):
    monkeypatch.setattr(rs, "subreddit_active", lambda name: True)
    s = rs.resolve("AAPL", "us", use_cache=False)
    assert s["short_name"] == "Apple" and s["ambiguous_name"] and s["subreddits"]["company"] == []
    assert rs.ambiguous("GE") and rs.ambiguous("Titan") and not rs.ambiguous("Nvidia")


def test_unknown_ticker_raises(offline):
    with pytest.raises(rs.UnknownTicker):
        rs.resolve("ZZZZZ", "us", use_cache=False)
    for bad, market in (("RELIANCE XYZ!", "in"), ("99999x", "hk"), ("", "hk")):
        with pytest.raises(rs.UnknownTicker):
            rs.normalize(bad, market)


def test_wikidata_miss_falls_back_to_yfinance_and_wikipedia_search(offline):
    s = rs.resolve("PLUG", "us", use_cache=False)
    assert offline["wikidata"] == [("PLUG", "us")] and offline["yf"] == ["PLUG"]
    assert (s["name"], s["short_name"], s["wiki"]["en"], s["source"], s["tracked"]) == \
        ("Plug Power Inc.", "Plug Power", "Plug_Power", "wikipedia_search", False)


def test_short_names_drop_company_suffixes():
    assert [rs.short_name(n) for n in ("NVIDIA Corporation", "Apple Inc.", "HDFC Bank Limited",
                                       "Titan Company Limited", "Alibaba Group Holding Ltd")] == \
        ["NVIDIA", "Apple", "HDFC Bank", "Titan", "Alibaba"]


def test_result_is_cached_for_30_days(offline, tmp_path, monkeypatch):
    monkeypatch.delenv("INDICATORLAB_CACHE", raising=False)
    monkeypatch.setenv("INDICATORLAB_DATA", str(tmp_path))
    first = rs.resolve("PLUG", "us")
    assert (tmp_path / "analyze" / "resolve" / "us" / "PLUG.json").exists()
    assert rs.resolve("plug", "us") == first and offline["yf"] == ["PLUG"]     # second call: cache, no yfinance


def test_wikidata_matches_exchange_by_label_and_reads_sitelinks(monkeypatch):
    rows = [{"companyLabel": "Wrong Co", "exchangeLabel": "Frankfurt Stock Exchange"},
            {"companyLabel": "Tencent", "exchangeLabel": "Hong Kong Stock Exchange",
             "en": "https://en.wikipedia.org/wiki/Tencent", "zh": "https://zh.wikipedia.org/wiki/%E8%85%BE%E8%AE%AF"}]
    seen = []
    monkeypatch.setattr(rs, "_sparql", lambda q: (seen.append(q), rows)[1])
    hit = rs.wikidata("0700", "hk")
    assert hit["name"] == "Tencent" and hit["wiki"] == {"en": "Tencent", "hi": None, "zh": "腾讯"}
    assert all(v in seen[0] for v in ('"700"', '"0700"', '"00700"'))
