"""Gemini explanations (src/analyze/explain.py) with a mocked client: no key, no network."""
import json
from types import SimpleNamespace

import pytest
from google.genai import errors

from src.analyze import explain as ex

STOCK = {"name": "Nvidia", "ticker": "NVDA", "market": "us"}
PART2 = {"week": "2026-11-09", "price": {"return": -0.08, "index_return": 0.01},
         "reddit": {"sentiment": {"positive": 0.2, "negative": 0.5, "neutral": 0.3, "net": -0.3},
                    "top_positive": ["r2"], "top_negative": ["r1"],
                    "posts": [{"id": "r1", "subreddit": "stocks", "title": "Huang steps down as CEO", "score": 900,
                               "label": "negative"},
                              {"id": "r2", "subreddit": "nvidia", "title": "New GPU launch", "score": 50,
                               "label": "positive"}]},
         "wikipedia": {"edits": [{"id": "w1", "comment": "CEO resignation", "size_delta": 300,
                                  "text": "Jensen Huang resigned as CEO.", "excluded": None},
                                 {"id": "w2", "comment": "rescue links", "size_delta": 5, "excluded": "bot"}]}}
NUMBERS = {"reddit_ratio": 4.2, "wikipedia_ratio": 18.0}


def answer(**over):
    body = {"summary": "Chatter jumped after reports that the CEO resigned.",
            "drivers": [{"reason": "The CEO resigned.", "evidence": ["r1", "w1"]}],
            "sentiment_read": "Most posts read negative.", "caveats": "Based on 2 posts and 1 edit."}
    return json.dumps({**body, **over})


class FakeClient:
    """Returns the queued responses in order and records the prompts it was sent."""

    def __init__(self, *responses):
        self.responses, self.prompts = list(responses), []
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.prompts.append(contents)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(text=r)


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(ex, "BUCKET", ex.TokenBucket(per_minute=10**9))


def test_good_response_is_returned_with_model_and_time():
    client = FakeClient(answer())
    out = ex.explain(STOCK, PART2, NUMBERS, client=client)
    assert out["status"] == "ok" and out["drivers"][0]["evidence"] == ["r1", "w1"] and out["model"]
    sent = json.loads(client.prompts[0])
    assert [p["id"] for p in sent["reddit_posts"]] == ["r1", "r2"]
    assert [e["id"] for e in sent["wikipedia_edits"]] == ["w1"]            # the bot edit is never sent


def test_citation_to_an_id_we_never_sent_is_retried_then_accepted():
    bad = answer(drivers=[{"reason": "A big post.", "evidence": ["r999"]}])
    client = FakeClient(bad, answer())
    assert ex.explain(STOCK, PART2, NUMBERS, client=client)["status"] == "ok"
    assert "r999" in client.prompts[1] and "rejected" in client.prompts[1]


def test_buy_recommendation_twice_is_unavailable():
    advice = answer(summary="Investors should buy the dip after the CEO news.")
    out = ex.explain(STOCK, PART2, NUMBERS, client=FakeClient(advice, advice))
    assert out["status"] == "unavailable" and "advice" in out["error"]


def test_invalid_json_then_good_answer():
    client = FakeClient("not json {", answer())
    assert ex.explain(STOCK, PART2, NUMBERS, client=client)["status"] == "ok" and len(client.prompts) == 2


def test_driver_without_evidence_and_price_target_are_rejected():
    with pytest.raises(ValueError, match="cites no evidence"):
        ex.validate(answer(drivers=[{"reason": "x", "evidence": []}]), {"r1"})
    with pytest.raises(ValueError, match="price target"):
        ex.validate(answer(caveats="Analysts raised the price target."), {"r1", "w1"})


def test_rate_limit_or_overload_marks_the_week_queued():
    limited = errors.APIError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    assert ex.explain(STOCK, PART2, NUMBERS, client=FakeClient(limited)) == {"status": "queued"}
    busy = errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
    assert ex.explain(STOCK, PART2, NUMBERS, client=FakeClient(busy)) == {"status": "queued"}


def test_no_key_means_unavailable(monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)     # never read the real .env
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    assert ex.explain(STOCK, PART2, NUMBERS)["status"] == "unavailable"
