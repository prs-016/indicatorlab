"""On-demand recent-edit sentiment (src/wiki_recent_edits.py) on synthetic edits: no network, no model."""
from datetime import UTC, datetime

import pandas as pd
import pytest

from src import wiki_recent_edits as wre

NOW = datetime(2026, 11, 20, 12, tzinfo=UTC)


def edit(revid, ts, tags=(), parentid=None):
    return {"title": "Apple_Inc.", "lang": "en", "revid": revid, "parentid": parentid or revid - 1,
            "timestamp": ts, "comment": f"edit {revid}", "tags": list(tags)}


EDITS = [edit(10, "2026-11-19T00:00:00Z"), edit(9, "2026-11-18T00:00:00Z", ["mw-reverted"]),
         edit(8, "2026-11-17T00:00:00Z", ["mw-rollback"]), edit(7, "2026-11-16T00:00:00Z"),
         edit(6, "2026-11-15T00:00:00Z"), edit(5, "2026-11-14T00:00:00Z")]
# what each edit adds, and FinBERT's net score for each sentence
ADDS = {10: ["Revenue rose to a record high this year.", "The company is based in Cupertino, California."],
        9: ["The company is a total fraud run by idiots."], 8: ["The company is a total fraud."],
        7: ["The company was fined two billion euros in March."], 6: [], 5: ["Profit fell sharply in the quarter."]}
NET = {"Revenue rose to a record high this year.": 0.9, "The company is based in Cupertino, California.": 0.0,
       "The company was fined two billion euros in March.": -0.8, "Profit fell sharply in the quarter.": -0.6,
       "The company is a total fraud run by idiots.": -0.9, "The company is a total fraud.": -0.9}


@pytest.fixture
def offline(monkeypatch):
    calls = []
    monkeypatch.setattr(wre, "map_titles", lambda market: {"AAPL": [("en", "Apple_Inc.")]})
    monkeypatch.setattr(wre, "recent_revisions", lambda title, now, days, limit, lang: EDITS[:limit])
    monkeypatch.setattr(wre, "compare", lambda frm, to, lang: (calls.append(to), str(to))[1])
    monkeypatch.setattr(wre, "added_sentences", lambda diff, min_words: ADDS[int(diff)])
    monkeypatch.setattr(wre, "score", lambda s: pd.DataFrame({"sentiment_net": [NET[x] for x in s]}))
    return calls


def test_reverts_and_reverted_edits_are_counted_but_not_diffed_or_ranked(offline):
    out = wre.recent_edit_sentiment("aapl", now=NOW)
    assert sorted(offline) == [5, 6, 7, 10]       # diffed in parallel; 9 (reverted) and 8 (rollback) skipped
    assert (out["ticker"], out["n_edits"], out["n_reverted"], out["n_reverts"]) == ("AAPL", 6, 1, 1)
    assert (out["n_with_text"], out["n_sentences"]) == (3, 4)          # edit 6 added no prose
    assert [e["revid"] for e in out["positive"]] == [10]
    assert [e["revid"] for e in out["negative"]] == [7, 5]             # most negative first


def test_an_edit_scores_the_mean_of_its_sentences_and_shows_its_strongest_one(offline):
    top = wre.recent_edit_sentiment("AAPL", now=NOW)["positive"][0]
    assert top["net"] == pytest.approx(0.45) and top["n_sentences"] == 2
    assert top["sentence"] == "Revenue rose to a record high this year."
    assert top["diff_url"] == "https://en.wikipedia.org/w/index.php?diff=10&oldid=9"


def test_limit_and_top_cap_the_lists(offline):
    out = wre.recent_edit_sentiment("AAPL", now=NOW, limit=2, top=1)
    assert out["n_edits"] == 2 and out["negative"] == [] and len(out["positive"]) == 1


def test_unknown_ticker_and_missing_ticker_answer_404_and_400(offline):
    assert wre.answer(None)[0] == 400
    status, body = wre.answer("ZZZZ")
    assert status == 404 and "ZZZZ" in body["detail"]


def test_edit_kind_reads_mediawiki_revert_tags():
    assert [wre.edit_kind(t) for t in (["mw-reverted", "mw-undo"], ["mw-manual-revert"], ["visualeditor"], [])] \
        == ["reverted", "revert", "edit", "edit"]
