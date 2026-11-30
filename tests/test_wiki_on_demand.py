"""Wikipedia for the any-stock search (src/wiki_on_demand.py): mocked API JSON, no network, no model."""
from datetime import UTC, datetime

import pandas as pd
import pytest

from src import wiki_on_demand as wod

STOCK = {"ticker": "NVDA", "market": "us", "wiki": {"en": "Nvidia", "hi": None, "zh": None}}
NOW = datetime(2026, 11, 20, 9, tzinfo=UTC)          # a Friday: the current week has Mon-Thu published


class Resp:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def test_views_add_the_top_redirect_and_end_with_a_partial_week(monkeypatch):
    monkeypatch.setattr(wod, "user_agent", dict)          # no WIKIMEDIA_CONTACT needed offline
    monkeypatch.setattr(wod, "redirects", lambda title, lang: ["NVIDIA", "Nvidia_Corp", "Dead_redirect"])
    monkeypatch.setattr(wod.SESSION, "get", lambda url, params, headers, timeout: Resp({"query": {"pages": [
        {"title": "NVIDIA", "pageviews": {"2026-11-01": 50, "2026-11-02": None}},
        {"title": "Nvidia Corp", "pageviews": {"2026-11-01": 5}},
        {"title": "Dead redirect", "pageviews": {}}]}}))
    assert wod.top_redirects("Nvidia") == ["NVIDIA", "Nvidia_Corp"]          # no-view redirects dropped

    monkeypatch.setattr(wod, "top_redirects", lambda title, lang: ["NVIDIA"])
    def views(title, start, end, lang, missing_ok):
        days = pd.date_range(start, end, freq="D")
        return pd.Series(100 if title == "Nvidia" else 10, index=days)
    monkeypatch.setattr(wod, "pageviews", views)
    out = wod.wiki_weekly_views(STOCK, now=NOW, use_cache=False)
    weeks = out["weeks"]
    assert out["redirects_added"] == ["NVIDIA"] and len(weeks) == 104 + 1
    assert weeks[-2] == {"week": "2026-11-09", "count": 7 * 110, "days_covered": 7}   # article + redirect
    assert weeks[-1] == {"week": "2026-11-16", "count": 4 * 110, "days_covered": 4}   # Mon-Thu
    assert all(w["days_covered"] == 7 for w in weeks[:-1])


def test_weekly_series_fills_missing_days_with_zero():
    daily = pd.Series({pd.Timestamp("2026-11-03"): 5})
    out = wod.weekly_series(daily, "wikipedia", pd.Timestamp("2026-11-12"), weeks=2)
    assert [w["count"] for w in out["weeks"]] == [0, 5, 0] and out["weeks"][-1]["days_covered"] == 4   # Mon Nov 9 - Thu Nov 12


def test_local_language_series_for_hk(monkeypatch):
    monkeypatch.setattr(wod, "views_for_title", lambda title, lang, source, now, use_cache:
                        {"source": source, "title": title, "weeks": []})
    out = wod.wiki_weekly_views({"market": "hk", "wiki": {"en": "Tencent", "zh": "腾讯"}}, use_cache=False)
    assert out["source"] == "wikipedia" and out["local"] == {"source": "wiki_zh", "title": "腾讯", "weeks": []}
    assert wod.wiki_weekly_views({"market": "us", "wiki": {"en": None}})["status"] == "no_article"


def test_a_failing_local_article_keeps_the_english_views(monkeypatch):
    from src.analyze.job import build_part1
    english = wod.weekly_series(pd.Series({pd.Timestamp("2026-11-03"): 5}), "wikipedia", pd.Timestamp("2026-11-12"), weeks=2)

    def views(title, lang, source, now, use_cache):
        if lang == "hi":
            raise ValueError("Cannot parse URI")
        return english
    monkeypatch.setattr(wod, "views_for_title", views)
    out = wod.wiki_weekly_views({"market": "in", "wiki": {"en": "Reliance_Industries", "hi": "रिलायन्स"}}, use_cache=False)
    assert out["weeks"] == english["weeks"] and out["local"]["status"] == "error" and out["local"]["source"] == "wiki_hi"
    part1 = build_part1({"status": "error", "error": "x"}, out, {"weeks": []})
    assert part1["wikipedia"].get("status") != "error" and part1["wiki_local"]["status"] == "error"
    assert part1["wiki_local"]["source"] == "wiki_hi" and part1["wiki_local"]["weeks"] == []


REVS = [  # newest first, as the API returns them with rvdir=older
    {"revid": 5, "parentid": 4, "timestamp": "2026-11-14T10:00:00Z", "user": "Editor", "comment": "add CEO news",
     "size": 1500, "tags": []},
    {"revid": 4, "parentid": 3, "timestamp": "2026-11-13T10:00:00Z", "user": "InternetArchiveBot",
     "comment": "rescue links", "size": 1300, "tags": []},
    {"revid": 3, "parentid": 2, "timestamp": "2026-11-12T10:00:00Z", "user": "1.2.3.4", "comment": "Undid revision",
     "size": 1250, "tags": ["mw-undo"]},
    {"revid": 2, "parentid": 1, "timestamp": "2026-11-11T10:00:00Z", "user": "Vandal", "comment": "",
     "size": 900, "tags": ["mw-reverted"]},
]


@pytest.fixture
def edits_offline(monkeypatch):
    monkeypatch.setattr(wod, "week_revisions", lambda title, week: REVS)
    monkeypatch.setattr(wod, "revision_size", lambda revid: 1250)          # parent of the oldest edit
    monkeypatch.setattr(wod, "compare", lambda frm, to: f"diff{to}")
    monkeypatch.setattr(wod, "added_sentences", lambda diff, min_words:
                        {"diff5": ["Jensen Huang resigned as chief executive officer this week."]}.get(diff, []))
    monkeypatch.setattr(wod, "score", lambda texts: pd.DataFrame(
        {"label": ["negative"] * len(texts), "sentiment_pos": 0.1, "sentiment_neg": 0.8, "sentiment_neu": 0.1}))


def test_spike_week_edits_size_deltas_and_exclusions(edits_offline):
    out = wod.wiki_spike_edits(STOCK, "2026-11-09")
    e = {x["id"]: x for x in out["edits"]}
    assert out["n_edits"] == 4 and out["n_scored"] == 1
    assert [e[i]["size_delta"] for i in ("w1", "w2", "w3", "w4")] == [200, 50, 350, -350]
    assert [e[i]["excluded"] for i in ("w1", "w2", "w3", "w4")] == [None, "bot", "revert", "reverted"]
    assert e["w1"]["label"] == "negative" and e["w1"]["probs"]["negative"] == 0.8
    assert e["w1"]["text"].startswith("Jensen Huang") and e["w2"]["label"] is None
    assert e["w1"]["diff_url"] == "https://en.wikipedia.org/w/index.php?diff=5&oldid=4"


def test_a_week_with_no_edits(monkeypatch):
    monkeypatch.setattr(wod, "week_revisions", lambda title, week: [])
    assert wod.wiki_spike_edits(STOCK, "2026-11-09") == {"n_edits": 0, "n_scored": 0, "edits": []}


def test_bot_and_revert_rules():
    assert wod.excluded({"user": "ClueBot NG"}) is None                     # name doesn't end in bot
    assert wod.excluded({"user": "AnomieBOT"}) == "bot" and wod.excluded({"user": "Cydebot"}) == "bot"
    assert wod.excluded({"user": "x", "comment": "Reverted edits by Y"}) == "revert"
    assert wod.excluded({"user": "x", "comment": "fix", "tags": ["mw-rollback"]}) == "revert"
