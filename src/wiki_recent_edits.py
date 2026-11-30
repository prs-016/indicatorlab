"""The last month of edits to a stock's Wikipedia article, scored by FinBERT on demand (dashboard search).

For one US ticker: the most recent `limit` edits (default 100) from the last `days` days (default 30)
to its English article(s), each diffed against its parent revision. Sentences an edit adds are scored
by the shared FinBERT scorer (src.wiki_sentiment.score), the same added-sentence rule and model the
strategies use. An edit's score is the mean net sentiment (pos - neg) of its sentences; the page lists
the most positive and most negative edits with their diff links.

Reverted edits (MediaWiki tag `mw-reverted`, mostly vandalism) and the reverts themselves
(`mw-undo`, `mw-rollback`, `mw-manual-revert`) are counted but not ranked, so vandalism that lived
for a minute does not top the list. This is live, post-cutoff data for display only: no strategy or
research table reads it.

    python -m src.wiki_recent_edits AAPL          # print the JSON for one stock
    python -m src.wiki_recent_edits serve         # local endpoint for the staging dashboard (port 8766)
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pandas as pd

from src.wiki_attention import ACTION_API_URL, REQUEST_TIMEOUT_S, SESSION, user_agent
from src.wiki_daily import map_titles
from src.wiki_sentiment import added_sentences, compare, params, score

DAYS = 30                 # look-back window, in days (dashboard spec)
LIMIT = 100               # most recent edits kept (dashboard spec)
TOP = 5                   # edits listed on each side
WORKERS = 4               # parallel diff requests: a light load on the Wikimedia API
REVERTED = {"mw-reverted"}
REVERTS = {"mw-undo", "mw-rollback", "mw-manual-revert"}
DIFF_URL = "https://{lang}.wikipedia.org/w/index.php?diff={revid}&oldid={parentid}"
PORT = 8766
ALLOWED_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8765",
                   "https://d2au8q59x7fud6.cloudfront.net"}


def recent_revisions(title: str, now: datetime, days: int = DAYS, limit: int = LIMIT,
                     lang: str = "en") -> list[dict]:
    """The newest `limit` revisions of one article made in the `days` before `now`, newest first."""
    q = {"action": "query", "prop": "revisions", "titles": title, "rvprop": "ids|timestamp|comment|user|tags",
         "rvlimit": limit, "rvdir": "older", "rvstart": f"{now:%Y-%m-%dT%H:%M:%SZ}",
         "rvend": f"{now - timedelta(days=days):%Y-%m-%dT%H:%M:%SZ}", "format": "json", "formatversion": 2}
    r = SESSION.get(ACTION_API_URL.format(lang=lang), params=q, headers=user_agent(), timeout=REQUEST_TIMEOUT_S)
    r.raise_for_status()
    page = r.json()["query"]["pages"][0]
    if page.get("missing"):
        raise ValueError(f"no Wikipedia page {page['title']!r}")
    return [{"title": title, "lang": lang, "revid": v["revid"], "parentid": v.get("parentid", 0),
             "timestamp": v["timestamp"], "comment": v.get("comment", ""), "tags": v.get("tags", [])}
            for v in page.get("revisions", [])]


def edit_kind(tags: list[str]) -> str:
    """'reverted' (undone later), 'revert' (undoes another edit) or 'edit'."""
    t = set(tags)
    return "reverted" if t & REVERTED else "revert" if t & REVERTS else "edit"


def rank_edits(edits: list[dict], sentences: pd.DataFrame, top: int = TOP) -> dict:
    """Most positive and most negative edits, from `sentences` (one row per sentence: revid, sentence, scores).

    An edit's `net` is the mean sentiment_net of its sentences; its `sentence` is the one that moves it
    most (the highest net for a positive edit, the lowest for a negative one). Only kind 'edit' is ranked.
    """
    per = sentences.groupby("revid").agg(net=("sentiment_net", "mean"), n_sentences=("sentence", "size"))
    best = sentences.loc[sentences.groupby("revid")["sentiment_net"].idxmax()].set_index("revid")["sentence"]
    worst = sentences.loc[sentences.groupby("revid")["sentiment_net"].idxmin()].set_index("revid")["sentence"]
    rows = []
    for e in edits:
        if e["kind"] != "edit" or e["revid"] not in per.index:
            continue
        p = per.loc[e["revid"]]
        rows.append({k: e[k] for k in ("revid", "timestamp", "comment", "title", "diff_url")}
                    | {"net": float(p["net"]), "n_sentences": int(p["n_sentences"]),
                       "_pos": best[e["revid"]], "_neg": worst[e["revid"]]})
    ranked = sorted(rows, key=lambda r: r["net"], reverse=True)
    pick = lambda rs, side: [{k: v for k, v in r.items() if not k.startswith("_")} | {"sentence": r[side]}
                             for r in rs]
    return {"positive": pick([r for r in ranked if r["net"] > 0][:top], "_pos"),
            "negative": pick([r for r in ranked[::-1] if r["net"] < 0][:top], "_neg")}


def recent_edit_sentiment(ticker: str, now: datetime | None = None, days: int = DAYS, limit: int = LIMIT,
                          top: int = TOP) -> dict:
    """The dashboard's answer for one US ticker: counts, then the `top` most positive and negative edits."""
    ticker = ticker.upper()
    titles = map_titles("US")
    if ticker not in titles:
        raise KeyError(f"{ticker} is not in the US Wikipedia universe")
    now = now or datetime.now(UTC)
    articles = [(lang, t) for lang, t in titles[ticker] if lang == "en"]
    edits = [e for lang, t in articles for e in recent_revisions(t, now, days, limit, lang)]
    edits = sorted(edits, key=lambda e: e["timestamp"], reverse=True)[:limit]
    for e in edits:
        e["kind"] = edit_kind(e["tags"])
        e["diff_url"] = DIFF_URL.format(lang=e["lang"], revid=e["revid"], parentid=e["parentid"])
    todo = [e for e in edits if e["kind"] == "edit" and e["parentid"]]
    min_words = params()["min_words"]
    with ThreadPoolExecutor(WORKERS) as pool:
        diffs = list(pool.map(lambda e: compare(e["parentid"], e["revid"], e["lang"]), todo))
    sents = pd.DataFrame([{"revid": e["revid"], "sentence": s}
                          for e, d in zip(todo, diffs) for s in added_sentences(d, min_words)],
                         columns=["revid", "sentence"])
    if len(sents):
        sents = pd.concat([sents, score(sents["sentence"].tolist())], axis=1)
    else:
        sents = sents.assign(sentiment_net=pd.Series(dtype=float))
    kinds = pd.Series([e["kind"] for e in edits]).value_counts()
    return {"ticker": ticker, "articles": [t for _, t in articles], "as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "days": days, "limit": limit, "n_edits": len(edits),
            "n_reverted": int(kinds.get("reverted", 0)), "n_reverts": int(kinds.get("revert", 0)),
            "n_with_text": int(sents["revid"].nunique()), "n_sentences": len(sents),
            **rank_edits(edits, sents, top)}


_CACHE: dict[tuple[str, str], dict] = {}


def cached(ticker: str) -> dict:
    """recent_edit_sentiment, kept per (ticker, UTC day) in this process, so a repeat search is instant."""
    key = (ticker.upper(), datetime.now(UTC).strftime("%Y-%m-%d"))
    if key not in _CACHE:
        _CACHE[key] = recent_edit_sentiment(ticker)
    return _CACHE[key]


def answer(ticker: str | None) -> tuple[int, dict]:
    """(HTTP status, JSON body) for a request: 400 without a ticker, 404 for one outside the universe."""
    if not ticker:
        return 400, {"detail": "pass ?ticker=AAPL"}
    try:
        return 200, cached(ticker)
    except KeyError as e:
        return 404, {"detail": str(e.args[0])}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, body = answer(parse_qs(urlparse(self.path).query).get("ticker", [None])[0])
        self.send_response(status)
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


def main(argv: list[str] | None = None) -> None:
    """`TICKER` prints one answer; `serve` runs the local endpoint (GET /?ticker=AAPL) on PORT."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("ticker", help="a US ticker, or 'serve'")
    a = p.parse_args(argv)
    if a.ticker == "serve":
        print(f"recent edit sentiment on http://127.0.0.1:{PORT}/?ticker=AAPL", file=sys.stderr)
        ThreadingHTTPServer(("127.0.0.1", PORT), _Handler).serve_forever()
    print(json.dumps(recent_edit_sentiment(a.ticker), indent=2))


if __name__ == "__main__":
    main()
