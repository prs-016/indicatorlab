"""Ticker lookup for the any-stock search: resolve(ticker, market) -> ResolvedStock (final-week contract).

Order: normalize -> our local lists (S&P 500, India and HK title maps, Jamal's/Jack's name tables when
they land) -> Wikidata (a listing on the right exchange with that ticker symbol) -> yfinance for the
name, then a Wikipedia search for the article. A ticker none of these knows, and that yfinance has no
price history for, raises UnknownTicker (the API answers 404 {"error": "unknown_ticker"}); a price provider
outage during an India lookup raises SymbolLookupUnavailable (retryable). India symbols, names and titles
come from Jamal's src/markets/india_symbols.py; a tracked company whose title he couldn't verify (12 of
the NIFTY 100) gets it from Wikidata only, never from a name search, which can land on a parent company.
Results are cached for 30 days under analyze/resolve/{market}/{TICKER}.json.

    python -m src.resolve NVDA us      # prints the ResolvedStock
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from urllib.parse import unquote

import pandas as pd

from src import config
from src.analyze.cache import RESOLVE_AGE, cache_get, cache_put
from src.india_wikipedia_mapping import PROXY_KINDS, load_india_titles
from src.markets.errors import UnknownTicker
from src.markets.india_symbols import INDIA_SUBREDDITS, india_names, normalize_in
from src.wiki_attention import ACTION_API_URL, REQUEST_TIMEOUT_S, SESSION, user_agent
from src.wiki_daily import map_titles

MARKETS = ("us", "in", "hk")
CONFIG_MARKET = {"us": "US", "in": "IN", "hk": "HK"}
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
# Exchange labels are matched by name, never by Wikidata item id (final-week contract, M1 step 3).
EXCHANGES = {"us": ("nasdaq", "new york stock exchange"),
             "in": ("national stock exchange of india", "bombay stock exchange"),
             "hk": ("hong kong",)}
NAME_SUFFIXES = ("inc", "incorporated", "corporation", "corp", "ltd", "limited", "holding", "holdings", "group",
                 "plc", "co", "company", "the")
SHORT_NAME_MAX_AMBIGUOUS = 3   # a short name this short ("GE", "AES") is always ambiguous
COMMON_WORDS = Path(__file__).with_name("resolve_common_words.txt")
MARKET_SUBREDDITS = {"us": ["stocks", "investing", "wallstreetbets"],
                     "in": list(INDIA_SUBREDDITS),     # Jamal's four, each with a verified 2026 post
                     # Jack's HK_SUBREDDITS replace these when they land
                     "hk": ["HongKong", "HKStockMarket", "ChinaStocks", "Chinesestocks"]}
SUBREDDIT_ACTIVE_DAYS = 365    # r/<short name> counts as the company's if it has a post this recent


# ---------------------------------------------------------------- normalize
def _clean(raw: str) -> str:
    return re.sub(r"[\s$]", "", str(raw or "")).upper()


def normalize_hk(raw: str) -> str:
    """HK yfinance symbol (four digits + .HK). Jack's src/markets/hk_symbols.normalize_hk replaces this stub."""
    try:
        from src.markets.hk_symbols import normalize_hk as jack
        return jack(raw)
    except ImportError:
        pass
    s = re.sub(r"^(HKEX|HK):", "", _clean(raw)).removesuffix(".HK")
    if not s.isdigit() or not 0 < int(s) < 100000:
        raise UnknownTicker(raw)
    return f"{int(s):04d}.HK"


def normalize(ticker: str, market: str) -> tuple[str, str]:
    """(ticker as shown, yfinance symbol): NVDA/NVDA, BRK.B/BRK-B, RELIANCE/RELIANCE.NS, 0700/0700.HK.

    India goes through Jamal's normalize_in: tracked NSE symbols resolve locally; BSE names and six-digit
    codes, and untracked NSE symbols, are checked against yfinance price history.
    """
    if market not in MARKETS:
        raise ValueError(f"market must be one of {MARKETS}")
    if market == "in":
        yf = normalize_in(ticker)
        return yf.rsplit(".", 1)[0], yf
    if market == "hk":
        yf = normalize_hk(ticker)
        return yf.removesuffix(".HK"), yf
    t = _clean(ticker)
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", t):
        raise UnknownTicker(ticker)
    return t.replace("-", "."), t.replace(".", "-")


# ---------------------------------------------------------------- local lists
@cache
def _sp500() -> pd.DataFrame:
    return pd.read_csv(config.ROOT / "config" / "us_sp500_wiki_titles.csv", dtype=str, keep_default_na=False)


@cache
def india_proxies() -> dict[str, tuple[str, str]]:
    """Approved parent / group articles for India stocks without their own (Jamal's ledger, approved
    2026-11-27): bare ticker -> (English title, "parent_proxy" | "group_proxy"). Display only: research runs
    keep the exact titles."""
    return {r.symbol: (r.title, r.kind) for r in load_india_titles().records
            if r.kind in PROXY_KINDS and r.lang == "en"}


def _team_names(market: str) -> dict:
    """Jamal's india_names(); Jack's hk_names() once his module lands, else {}."""
    if market == "in":
        return india_names()
    try:
        if market == "hk":
            from src.markets.hk_symbols import hk_names
            return hk_names()
    except ImportError:
        pass
    return {}


def local(ticker: str, yf: str, market: str) -> dict | None:
    """Name, aliases and article titles from our own tables, or None if the stock isn't in them."""
    if market == "us":
        hit = _sp500()[_sp500()["ticker"].str.replace("-", ".") == ticker]
        if hit.empty:
            return None
        row = hit.iloc[0]
        return {"name": row["name"], "label": row["name"], "aliases": [],
                "wiki": {"en": row["title"] if row["status"] == "ok" else None}}
    team = _team_names(market)
    entry = team.get(yf) or team.get(ticker)
    titles = dict(map_titles(CONFIG_MARKET[market]).get(yf) or map_titles(CONFIG_MARKET[market]).get(ticker) or [])
    if not entry and not titles:
        return None
    entry = entry or {}
    name = entry.get("name") or (titles.get("en") or "").replace("_", " ") or None
    return {"name": name, "label": entry.get("short_name") or name, "aliases": list(entry.get("aliases", [])),
            "ambiguous": entry.get("ambiguous"),
            "wiki": {"en": entry.get("wiki_en") or titles.get("en"), "hi": entry.get("wiki_hi") or titles.get("hi"),
                     "zh": entry.get("wiki_zh") or titles.get("zh")}}


# ---------------------------------------------------------------- remote lookups (mocked in tests)
def _sparql(query: str) -> list[dict]:
    r = SESSION.get(WIKIDATA_SPARQL, params={"query": query, "format": "json"},
                    headers={**user_agent(), "Accept": "application/sparql-results+json"}, timeout=REQUEST_TIMEOUT_S)
    r.raise_for_status()
    return [{k: v["value"] for k, v in b.items()} for b in r.json()["results"]["bindings"]]


def _title(url: str | None) -> str | None:
    return unquote(url.rsplit("/wiki/", 1)[1]) if url else None


def wikidata(ticker: str, market: str) -> dict | None:
    """The company listed on this market's exchange under one of the ticker's spellings, with its articles."""
    variants = {ticker, ticker.replace(".", "-"), ticker.replace("-", ".")}
    if market == "hk":
        n = int(ticker)
        variants = {str(n), f"{n:04d}", f"{n:05d}"}
    values = " ".join(json.dumps(v) for v in sorted(variants))
    q = f"""SELECT ?company ?companyLabel ?exchangeLabel ?en ?hi ?zh WHERE {{
  VALUES ?sym {{ {values} }}
  ?company p:P414 ?st . ?st pq:P249 ?sym ; ps:P414 ?exchange .
  OPTIONAL {{ ?en schema:about ?company ; schema:isPartOf <https://en.wikipedia.org/> . }}
  OPTIONAL {{ ?hi schema:about ?company ; schema:isPartOf <https://hi.wikipedia.org/> . }}
  OPTIONAL {{ ?zh schema:about ?company ; schema:isPartOf <https://zh.wikipedia.org/> . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}} LIMIT 10"""
    for row in _sparql(q):
        if any(e in row.get("exchangeLabel", "").lower() for e in EXCHANGES[market]):
            return {"name": row["companyLabel"], "label": row["companyLabel"], "aliases": [],
                    "wiki": {lang: _title(row.get(lang)) for lang in ("en", "hi", "zh")}}
    return None


def yf_info(yf_symbol: str) -> dict:
    """{"name", "short_name", "has_history"} from yfinance (empty names if it has no info)."""
    import yfinance
    t = yfinance.Ticker(yf_symbol)
    try:
        info = t.info or {}
    except Exception:  # noqa: BLE001 - yfinance raises assorted errors (HTTP 404, JSON) for unknown symbols
        info = {}
    try:
        has_history = not t.history(period="1mo").empty
    except Exception:  # noqa: BLE001 - same: no history is the answer
        has_history = False
    return {"name": info.get("longName"), "short_name": info.get("shortName"), "has_history": has_history}


def wikipedia_search(name: str) -> str | None:
    """English article of the first search hit for '<name> company' that has a Wikidata item."""
    q = {"action": "query", "generator": "search", "gsrsearch": f"{name} company", "gsrlimit": 5,
         "prop": "pageprops", "ppprop": "wikibase_item", "format": "json", "formatversion": 2}
    r = SESSION.get(ACTION_API_URL.format(lang="en"), params=q, headers=user_agent(), timeout=REQUEST_TIMEOUT_S)
    r.raise_for_status()
    pages = sorted(r.json().get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
    hit = next((p for p in pages if p.get("pageprops", {}).get("wikibase_item")), None)
    return hit["title"].replace(" ", "_") if hit else None


def subreddit_active(name: str, now: datetime | None = None) -> bool:
    """True if r/<name> has a post in the last year (Joshua's Arctic Shift client)."""
    from src.reddit.arctic_client import ArcticShiftClient, ArcticShiftError
    after = ((now or datetime.now(UTC)) - timedelta(days=SUBREDDIT_ACTIVE_DAYS)).strftime("%Y-%m-%d")
    try:
        body = ArcticShiftClient().get("posts/search", {"subreddit": name, "after": after, "limit": 1}).body
    except ArcticShiftError:
        return False
    return bool(body.get("data"))


# ---------------------------------------------------------------- names
def short_name(name: str) -> str:
    """'NVIDIA Corporation' -> 'NVIDIA', 'Apple Inc.' -> 'Apple', 'HDFC Bank Limited' -> 'HDFC Bank'."""
    words = re.sub(r"[,.]", " ", name).split()
    while len(words) > 1 and words[-1].lower() in NAME_SUFFIXES:
        words.pop()
    return " ".join(words)


@cache
def _common_words() -> frozenset[str]:
    lines = COMMON_WORDS.read_text().splitlines()
    return frozenset(w.strip().lower() for w in lines if w.strip() and not w.startswith("#"))


def ambiguous(short: str) -> bool:
    """True if the short name is an everyday word (Apple, Target, Titan) or 3 letters or fewer."""
    s = short.lower()
    return len(s.replace(" ", "")) <= SHORT_NAME_MAX_AMBIGUOUS or s in _common_words()


def same_company(a: str, b: str) -> bool:
    """True if two names are one company once suffixes go: 'Siemens Ltd.' = 'Siemens Limited', not 'ABB Group'
    = 'ABB India Ltd.'."""
    def key(name):
        return re.sub(r"[^a-z0-9]", "", short_name(name).lower())
    return key(a) == key(b)


def _dedupe(items) -> list[str]:
    seen, out = set(), []
    for x in items:
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


# ---------------------------------------------------------------- resolve
def resolve(ticker: str, market: str, use_cache: bool = True) -> dict:
    """ResolvedStock for any US, India (in) or HK (hk) ticker; raises UnknownTicker."""
    market = market.lower()
    t, yf = normalize(ticker, market)
    key = f"analyze/resolve/{market}/{t}.json"
    if use_cache and (hit := cache_get(key, RESOLVE_AGE)):
        return hit
    found, source, tracked = local(t, yf, market), "local_list", True
    proxy = {}
    # a tracked India stock without its own article: the approved parent or group article, labelled as such
    if found is not None and market == "in" and not found["wiki"].get("en") and t in india_proxies():
        title, kind = india_proxies()[t]
        found["wiki"] = {**found["wiki"], "en": title}
        proxy = {"en": kind}
    # a tracked stock without a verified article (Jamal's 12): try Wikidata, but only a listing whose name is the
    # listed company's own. Wikidata lists ABB Group on the NSE as "ABB", so a listing alone can be the parent.
    # Its titles fill the gaps, never replace a verified one; the name search is never used here.
    if found is not None and not found["wiki"].get("en") and (listed := wikidata(t, market)) \
            and same_company(listed["name"], found["name"]):
        found["wiki"] = {lang: found["wiki"].get(lang) or listed["wiki"].get(lang) for lang in ("en", "hi", "zh")}
    if found is None:
        tracked = False
        found, source = wikidata(t, market), "wikidata"
    if found is None:
        info = yf_info(yf)
        if not info["name"] and not info["has_history"]:
            raise UnknownTicker(ticker)
        name = info["name"] or info["short_name"] or t
        en = wikipedia_search(name)
        # longName strips to a cleaner short name than yfinance's shortName ("TITAN" vs "Titan Company Limited")
        found = {"name": name, "label": name, "aliases": [info["short_name"]], "wiki": {"en": en}}
        source = "wikipedia_search" if en else "yfinance"
    short = short_name(found["label"] or found["name"])
    wiki = {lang: found["wiki"].get(lang) for lang in ("en", "hi", "zh")}
    is_ambiguous = bool(found.get("ambiguous")) or ambiguous(short)
    company = short.replace(" ", "")
    # r/<short name> of an everyday word (r/Titan, r/Apple) is usually about something else
    company_subs = [company] if not is_ambiguous and subreddit_active(company) else []
    stock = {"ticker": t, "market": market, "yf_symbol": yf, "name": found["name"], "short_name": short,
             "aliases": _dedupe([short, found["label"], *found["aliases"], f"${t}"]),
             "ambiguous_name": is_ambiguous, "wiki": wiki,
             "subreddits": {"company": company_subs,
                            "market": MARKET_SUBREDDITS[market]},
             "tracked": tracked, "source": source, "wiki_proxy": proxy}
    if use_cache:
        cache_put(key, stock)
    return stock


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("ticker")
    p.add_argument("market", choices=MARKETS)
    p.add_argument("--no-cache", action="store_true")
    a = p.parse_args()
    print(json.dumps(resolve(a.ticker, a.market, use_cache=not a.no_cache), indent=2, ensure_ascii=False))
