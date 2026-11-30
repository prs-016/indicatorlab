"""Wikipedia for the any-stock search: weekly pageviews (Part 1) and one spike week's edits (Part 2).

wiki_weekly_views(stock): daily user pageviews of the stock's English article plus its 5 most-viewed
redirects (views under an old title after a rename), summed to Monday weeks: `analyze.history_weeks`
full weeks plus the current partial one, in the contract's weekly series format. India and HK stocks
also get their Hindi / Chinese article as a separate series (wiki_hi / wiki_zh), shown on the chart but
not used for spike flags. Cached 24 hours per article.

wiki_spike_edits(stock, week_monday): the `wikipedia` block of a Part 2 object. Every revision of the
English article in that week, newest first, with its size change and the text it added scored by the
shared FinBERT scorer (the same added-sentence rule as src/wiki_sentiment). Bot edits and reverts are
counted in n_edits and listed, but marked `excluded` so they never reach Gemini.

    python -m src.wiki_on_demand NVDA us                 # weekly views
    python -m src.wiki_on_demand NVDA us 2026-11-09      # that week's edits
"""
from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pandas as pd

from src import config
from src.analyze.cache import WIKI_VIEWS_AGE, cache_get, cache_put
from src.wiki_attention import (
    ACTION_API_URL,
    REQUEST_TIMEOUT_S,
    SESSION,
    pageviews,
    redirects,
    user_agent,
)
from src.wiki_recent_edits import DIFF_URL, REVERTED, REVERTS, WORKERS
from src.wiki_sentiment import added_sentences, compare, params, score

TOP_REDIRECTS = 5           # redirects whose views are added in (final-week contract, M2 step 2)
RANK_DAYS = 60              # redirects are ranked by their views over the last 60 days (prop=pageviews)
TITLES_PER_QUERY = 50       # MediaWiki's limit on titles per query
MAX_SCORED_EDITS = 50       # edits whose added text FinBERT scores, newest first
TEXT_CHARS = 300            # characters of added text kept per edit (what Gemini is shown)
LOCAL_LANG = {"in": "hi", "hk": "zh"}
BOT_USER = re.compile(r"bot$", re.IGNORECASE)
REVERT_COMMENT = re.compile(r"^(Reverted|Undid)\b")


# ---------------------------------------------------------------- Part 1: weekly views
def top_redirects(title: str, lang: str = "en", n: int = TOP_REDIRECTS) -> list[str]:
    """The `n` redirects to `title` with the most views over the last RANK_DAYS days."""
    names = redirects(title, lang)
    views: dict[str, int] = {}
    for i in range(0, len(names), TITLES_PER_QUERY):
        q = {"action": "query", "prop": "pageviews", "titles": "|".join(names[i:i + TITLES_PER_QUERY]),
             "pvipdays": RANK_DAYS, "format": "json", "formatversion": 2}
        r = SESSION.get(ACTION_API_URL.format(lang=lang), params=q, headers=user_agent(), timeout=REQUEST_TIMEOUT_S)
        r.raise_for_status()
        for page in r.json()["query"]["pages"]:
            views[page["title"].replace(" ", "_")] = sum(v or 0 for v in (page.get("pageviews") or {}).values())
    return sorted((t for t in views if views[t] > 0), key=lambda t: -views[t])[:n]


def weekly_series(daily: pd.Series, source: str, end: pd.Timestamp, weeks: int) -> dict:
    """Daily counts -> the contract's weekly series: `weeks` full Monday weeks plus the week holding `end`.

    Missing days count as 0; the last week's days_covered is the number of its days up to `end`.
    """
    current = end.normalize() - pd.Timedelta(days=end.dayofweek)
    start = current - pd.Timedelta(weeks=weeks)
    days = daily.reindex(pd.date_range(start, end.normalize(), freq="D"), fill_value=0)
    by_week = days.groupby(days.index - pd.to_timedelta(days.index.dayofweek, unit="D")).agg(["sum", "size"])
    return {"source": source, "weeks": [{"week": str(w.date()), "count": int(s), "days_covered": int(n)}
                                        for w, (s, n) in by_week.iterrows()]}


def article_daily(title: str, lang: str, start: pd.Timestamp, end: pd.Timestamp) -> tuple[pd.Series, list[str]]:
    """Daily views of an article plus its top redirects, and the redirects that were added in."""
    extra = top_redirects(title, lang)
    total = pageviews(title, start, end, lang, missing_ok=True)
    for t in extra:
        total = total + pageviews(t, start, end, lang, missing_ok=True)
    return total, extra


def last_day(now: datetime | None = None) -> pd.Timestamp:
    """Yesterday (UTC): the newest day the pageviews API publishes."""
    return pd.Timestamp((now or datetime.now(UTC)).date()) - pd.Timedelta(days=1)


def views_for_title(title: str, lang: str, source: str, now: datetime | None = None, use_cache: bool = True) -> dict:
    """Weekly series of one article (with redirects), cached under analyze/wiki_views/{lang}/{title}.json."""
    key = f"analyze/wiki_views/{lang}/{title}.json"
    if use_cache and (hit := cache_get(key, WIKI_VIEWS_AGE)):
        return hit
    weeks = config.load()["analyze"]["history_weeks"]
    end = last_day(now)
    start = end - pd.Timedelta(days=end.dayofweek) - pd.Timedelta(weeks=weeks)
    daily, extra = article_daily(title, lang, start, end)
    if len(daily) and daily.iloc[-1] == 0 and daily.iloc[-2:].sum() > 0:
        end -= pd.Timedelta(days=1)        # yesterday not published yet: don't count it as a zero day
    out = {**weekly_series(daily, source, end, weeks), "title": title, "lang": lang, "redirects_added": extra}
    if use_cache:
        cache_put(key, out)
    return out


def wiki_weekly_views(stock: dict, now: datetime | None = None, use_cache: bool = True) -> dict:
    """English weekly views (sets the spike flags), with the Hindi / Chinese series under `local` if any.

    A stock without an English article returns status "no_article" and no weeks.
    """
    en = stock["wiki"].get("en")
    if not en:
        return {"source": "wikipedia", "status": "no_article", "weeks": []}
    out = views_for_title(en, "en", "wikipedia", now, use_cache)
    lang = LOCAL_LANG.get(stock["market"])
    if lang and stock["wiki"].get(lang):
        try:
            local = views_for_title(stock["wiki"][lang], lang, f"wiki_{lang}", now, use_cache)
        except Exception as e:  # noqa: BLE001 - the local article is extra; its failure must not hide the English views
            local = {"source": f"wiki_{lang}", "status": "error", "error": f"{type(e).__name__}: {e}"[:200]}
        out = {**out, "local": local}
    return out


# ---------------------------------------------------------------- Part 2: one week's edits
def week_revisions(title: str, week: pd.Timestamp, lang: str = "en") -> list[dict]:
    """Every revision of `title` from Monday 00:00 to the next Monday 00:00 UTC, newest first."""
    q = {"action": "query", "prop": "revisions", "titles": title, "rvprop": "ids|timestamp|user|comment|size|tags",
         "rvlimit": "max", "rvdir": "older", "rvstart": f"{week + pd.Timedelta(days=7):%Y-%m-%dT%H:%M:%SZ}",
         "rvend": f"{week:%Y-%m-%dT%H:%M:%SZ}", "format": "json", "formatversion": 2}
    revs = []
    while True:
        r = SESSION.get(ACTION_API_URL.format(lang=lang), params=q, headers=user_agent(), timeout=REQUEST_TIMEOUT_S)
        r.raise_for_status()
        data = r.json()
        revs += data["query"]["pages"][0].get("revisions", [])
        if "continue" not in data:
            # rvstart is inclusive: an edit at exactly next Monday 00:00 belongs to the next week
            return [v for v in revs if v["timestamp"] < f"{week + pd.Timedelta(days=7):%Y-%m-%dT%H:%M:%SZ}"]
        q.update(data["continue"])


def revision_size(revid: int, lang: str = "en") -> int | None:
    """Size in bytes of one revision (the parent of a week's oldest edit), None if hidden or missing."""
    q = {"action": "query", "prop": "revisions", "revids": revid, "rvprop": "size", "format": "json",
         "formatversion": 2}
    r = SESSION.get(ACTION_API_URL.format(lang=lang), params=q, headers=user_agent(), timeout=REQUEST_TIMEOUT_S)
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", [])
    revs = pages[0].get("revisions", []) if pages else []
    return revs[0].get("size") if revs else None


def excluded(rev: dict) -> str | None:
    """'bot', 'revert' (undoes an edit) or 'reverted' (later undone): kept out of Gemini; else None."""
    tags = set(rev.get("tags", []))
    if BOT_USER.search(rev.get("user", "")):
        return "bot"
    if tags & REVERTS or REVERT_COMMENT.match(rev.get("comment", "")):
        return "revert"
    if tags & REVERTED:
        return "reverted"
    return None


def wiki_spike_edits(stock: dict, week_monday: str) -> dict:
    """The `wikipedia` block of Part 2 for one spike week: {"n_edits", "n_scored", "edits": [...]}.

    Edits are newest first with ids w1, w2 ...; the newest MAX_SCORED_EDITS that are not excluded get
    their added text (first TEXT_CHARS characters) and a FinBERT label and probabilities.
    """
    title = stock["wiki"].get("en")
    if not title:
        return {"n_edits": 0, "n_scored": 0, "edits": []}
    week = pd.Timestamp(week_monday)
    revs = week_revisions(title, week)
    sizes = [v.get("size") for v in revs]
    parent_of_oldest = revision_size(revs[-1]["parentid"]) if revs and revs[-1].get("parentid") else None
    edits = []
    for i, v in enumerate(revs):
        parent = sizes[i + 1] if i + 1 < len(revs) else parent_of_oldest
        edits.append({"id": f"w{i + 1}", "revid": v["revid"], "timestamp": v["timestamp"], "user": v.get("user", ""),
                      "comment": v.get("comment", ""),
                      "size_delta": v["size"] - parent if v.get("size") is not None and parent is not None else None,
                      "excluded": excluded(v), "text": "", "label": None, "probs": None,
                      "diff_url": DIFF_URL.format(lang="en", revid=v["revid"], parentid=v.get("parentid", 0))})
    todo = [(e, v) for e, v in zip(edits, revs) if not e["excluded"] and v.get("parentid")][:MAX_SCORED_EDITS]
    min_words = params()["min_words"]
    with ThreadPoolExecutor(WORKERS) as pool:
        diffs = list(pool.map(lambda ev: compare(ev[1]["parentid"], ev[1]["revid"]), todo))
    for (e, _), diff in zip(todo, diffs):
        e["text"] = " ".join(added_sentences(diff, min_words))[:TEXT_CHARS]
    scored = [e for e, _ in todo if e["text"]]
    if scored:
        s = score([e["text"] for e in scored])
        for e, row in zip(scored, s.itertuples()):
            e["label"] = row.label
            e["probs"] = {"positive": row.sentiment_pos, "negative": row.sentiment_neg, "neutral": row.sentiment_neu}
    return {"n_edits": len(edits), "n_scored": len(scored), "edits": edits}


if __name__ == "__main__":
    from src.resolve import resolve
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("ticker")
    p.add_argument("market")
    p.add_argument("week", nargs="?", help="a Monday, YYYY-MM-DD: print that week's edits")
    a = p.parse_args()
    s = resolve(a.ticker, a.market)
    out = wiki_spike_edits(s, a.week) if a.week else wiki_weekly_views(s, use_cache=False)
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
