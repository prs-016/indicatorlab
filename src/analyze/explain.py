"""Gemini's explanation of one spike week, from the posts and edits we show (final-week contract, M4).

Gemini sees only short local ids (r1... for Reddit posts, w1... for Wikipedia edits), the week's numbers
and the stock's return, and must cite those ids. Its answer is checked before the page sees it: valid
JSON in the schema, 1-4 drivers each citing evidence we actually sent, and no buy/sell/hold advice or
price target. A failed check is retried once with the error added; a second failure returns
{"status": "unavailable"} ("Explanation unavailable" on the page). An HTTP 429 (rate limit) or 503 (model
overloaded) returns {"status": "queued"} ("explanation coming"); the job retries it on a later read.

Model: config `gemini.model`. Key: GEMINI_API_KEY (.env), else SSM /indicatorlab/gemini_api_key on AWS.
Calls go through a token bucket kept below the free tier's per-minute limit.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import UTC, datetime

from pydantic import BaseModel, Field, ValidationError

from src import config

log = logging.getLogger("analyze.explain")

SSM_KEY_PARAM = "/indicatorlab/gemini_api_key"
TEMPERATURE = 0.2           # contract, M4 step 2
TOP_POSTS = 40              # posts sent by rank, plus every top_positive / top_negative post
MAX_EDITS = 20              # non-excluded Wikipedia edits sent
TEXT_CHARS = 300            # characters of a post body or an edit's added text
MAX_DRIVERS = 4
# Free-tier per-minute limits are shown only in AI Studio (aistudio.google.com/rate-limit), not in the
# docs; this stays below them. Raise it once the account's real limit is checked.
REQUESTS_PER_MINUTE = 5

SYSTEM_PROMPT = (
    "You explain why online attention to a stock spiked in one week. Use ONLY the data provided: weekly "
    "counts, the stock's return that week, and the numbered Reddit posts (r1...) and Wikipedia edits (w1...). "
    "Do not use outside knowledge, do not mention events that are not in the posts or edits, and do not guess "
    "prices or numbers. Every reason you give must cite at least one evidence id. If the posts don't show a "
    "clear reason, say that plainly. Never recommend buying, selling or holding, and never predict future "
    "prices. Write plainly in short sentences."
)
ADVICE = re.compile(r"\b(should|recommend)\b.*\b(buy|sell|hold)\b", re.IGNORECASE | re.DOTALL)
PRICE_TARGET = re.compile(r"\b(price target|target price|price objective)\b", re.IGNORECASE)


class Driver(BaseModel):
    """One reason for the spike and the evidence ids that support it."""
    reason: str
    evidence: list[str]


class Explanation(BaseModel):
    """The response schema Gemini must fill."""
    summary: str = Field(description="At most 60 words.")
    drivers: list[Driver] = Field(description="1 to 4 reasons, each citing evidence ids.")
    sentiment_read: str = Field(description="One sentence on the FinBERT positive/negative/neutral split.")
    caveats: str


class TokenBucket:
    """At most `per_minute` calls a minute, spread evenly; `take` blocks until a call is allowed."""

    def __init__(self, per_minute: int):
        self.interval = 60.0 / per_minute
        self.next_at = 0.0
        self.lock = threading.Lock()

    def take(self) -> None:
        with self.lock:
            now = time.monotonic()
            wait = max(0.0, self.next_at - now)
            self.next_at = max(now, self.next_at) + self.interval
        if wait:
            time.sleep(wait)


BUCKET = TokenBucket(REQUESTS_PER_MINUTE)


TRY_LATER = {429, 503}      # rate limited, model overloaded: both temporary


class RateLimited(Exception):
    """Gemini answered 429 or 503: try again later."""


# ---------------------------------------------------------------- prompt
def evidence(part2: dict) -> tuple[list[dict], list[dict]]:
    """(posts, edits) shown to Gemini: top posts by rank plus the top positive/negative ones, and
    non-excluded edits with added text or a comment."""
    reddit = part2.get("reddit") or {}
    posts = reddit.get("posts") or []
    keep = {p["id"] for p in posts[:TOP_POSTS]} | set(reddit.get("top_positive", [])) | \
        set(reddit.get("top_negative", []))
    sent_posts = [{"id": p["id"], "subreddit": p.get("subreddit"), "title": p.get("title"),
                   "body": (p.get("selftext") or p.get("body") or "")[:TEXT_CHARS], "score": p.get("score"),
                   "label": p.get("label")} for p in posts if p["id"] in keep]
    edits = [e for e in (part2.get("wikipedia") or {}).get("edits", []) if not e.get("excluded")][:MAX_EDITS]
    sent_edits = [{"id": e["id"], "comment": e.get("comment"), "size_delta": e.get("size_delta"),
                   "added_text": (e.get("text") or "")[:TEXT_CHARS]} for e in edits]
    return sent_posts, sent_edits


def user_prompt(stock: dict, part2: dict, numbers: dict) -> tuple[str, set[str]]:
    """The JSON prompt and the evidence ids it contains."""
    posts, edits = evidence(part2)
    blob = {"stock": {"name": stock.get("name"), "ticker": stock.get("ticker"), "market": stock.get("market")},
            "week": part2["week"], "attention": numbers, "price": part2.get("price"),
            "finbert_reddit": (part2.get("reddit") or {}).get("sentiment"),
            "reddit_posts": posts, "wikipedia_edits": edits}
    return json.dumps(blob, ensure_ascii=False, default=str), {p["id"] for p in posts} | {e["id"] for e in edits}


# ---------------------------------------------------------------- validation
def validate(text: str, ids: set[str]) -> dict:
    """The parsed explanation, or ValueError saying what is wrong with it."""
    try:
        out = Explanation.model_validate_json(text)
    except ValidationError as e:
        raise ValueError(f"response is not valid JSON in the schema: {e.errors()[0]['msg']}") from e
    if not 1 <= len(out.drivers) <= MAX_DRIVERS:
        raise ValueError(f"give 1 to {MAX_DRIVERS} drivers, not {len(out.drivers)}")
    for d in out.drivers:
        if not d.evidence:
            raise ValueError(f"driver {d.reason[:40]!r} cites no evidence")
        unknown = [x for x in d.evidence if x not in ids]
        if unknown:
            raise ValueError(f"evidence ids {unknown} were not in the data; cite only the ids provided")
    words = " ".join([out.summary, out.sentiment_read, out.caveats, *(d.reason for d in out.drivers)])
    if ADVICE.search(words) or PRICE_TARGET.search(words):
        raise ValueError("the text gives investment advice or a price target; describe, don't recommend")
    return out.model_dump()


# ---------------------------------------------------------------- calling Gemini
def api_key() -> str | None:
    """GEMINI_API_KEY from the environment (.env), else the SSM SecureString on AWS, else None."""
    from dotenv import load_dotenv
    load_dotenv()                            # a variable already set in the environment wins
    if key := os.getenv("GEMINI_API_KEY"):
        return key
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        import boto3
        return boto3.client("ssm").get_parameter(Name=SSM_KEY_PARAM, WithDecryption=True)["Parameter"]["Value"]
    return None


def _call(client, model: str, prompt: str) -> str:
    """One generate_content call; raises RateLimited on HTTP 429 or 503."""
    from google.genai import errors, types
    BUCKET.take()
    try:
        r = client.models.generate_content(
            model=model, contents=prompt,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=TEMPERATURE,
                                               response_mime_type="application/json", response_schema=Explanation))
    except errors.APIError as e:
        if e.code in TRY_LATER:
            raise RateLimited from e
        raise
    return r.text or ""


def explain(stock: dict, part2: dict, numbers: dict, client=None) -> dict:
    """The `explanation` block of Part 2: status ok / unavailable / queued (see the module docstring)."""
    model = config.load()["gemini"]["model"]
    if client is None:
        key = api_key()
        if not key:
            return {"status": "unavailable", "error": "no Gemini key configured"}
        from google import genai
        client = genai.Client(api_key=key)
    prompt, ids = user_prompt(stock, part2, numbers)
    if not ids:
        return {"status": "unavailable", "error": "no posts or edits to explain"}
    error = None
    for _ in range(2):                       # first try, then one retry with the error added
        text = prompt if error is None else f"{prompt}\n\nYour previous answer was rejected: {error}. Fix it."
        try:
            out = validate(_call(client, model, text), ids)
        except RateLimited:
            return {"status": "queued"}
        except ValueError as e:
            error = str(e)
            log.warning("gemini answer rejected: %s", error)
            continue
        return {"status": "ok", **out, "model": model,
                "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    return {"status": "unavailable", "error": error}
