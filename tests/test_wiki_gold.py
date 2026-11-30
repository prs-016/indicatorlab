"""The FinBERT gold-label check (src/wiki_gold.py) on synthetic sentences: no model, no network."""
import pandas as pd
import pytest

from src import wiki_gold

TEST = ("2022-01-01", "2026-10-31")


def sentences() -> pd.DataFrame:
    rows = [("AAPL", "2021-12-27", "Train-period sentence.", "neutral"),      # before the test split
            ("AAPL", "2026-10-26", "Week runs past the split end.", "neutral"),
            ("AAPL", "2022-01-03", "Revenue rose 20%.", "positive"),
            ("AAPL", "2022-01-03", "Revenue rose 20%.", "positive"),          # repeated in its ticker-week
            ("MSFT", "2023-05-01", "The company was fined.", "negative"),
            ("MSFT", "2024-02-05", "It is based in Redmond.", "neutral"),
            ("NVDA", "2025-07-14", "Sales fell sharply.", "positive")]        # FinBERT wrong on purpose
    return pd.DataFrame(rows, columns=["ticker", "week", "sentence", "label"]).assign(
        sentiment_pos=0.1, sentiment_neg=0.1, sentiment_neu=0.8)


def test_sample_draws_distinct_test_sentences_without_finbert_output():
    out = wiki_gold.draw(sentences(), TEST, n=10, seed=42)
    assert len(out) == 4 and out["sentence"].is_unique                    # train week, late week, duplicate out
    assert list(out.columns) == ["item_id", "ticker", "week", "sentence", "label", "note"]
    assert (out["label"] == "").all() and not any(c.startswith("sentiment") for c in out)
    assert out.equals(wiki_gold.draw(sentences(), TEST, n=10, seed=42))   # seeded
    assert len(wiki_gold.draw(sentences(), TEST, n=2, seed=42)) == 2


def test_short_codes_and_blanks_normalise():
    assert [wiki_gold.normalise(x) for x in ["p", " N", "u", "s", "Positive ", "", None]] == \
        ["positive", "negative", "neutral", "skip", "positive", "", ""]


def labelled(labels: list[str]) -> pd.DataFrame:
    out = wiki_gold.draw(sentences(), TEST, n=10, seed=42)
    return out.assign(label=labels)


def test_grade_scores_finbert_and_the_neutral_baseline():
    truth = {"Revenue rose 20%.": "p", "The company was fined.": "n", "It is based in Redmond.": "u",
             "Sales fell sharply.": "n"}
    lab = labelled([""] * 4)
    lab["label"] = lab["sentence"].map(truth)
    res = wiki_gold.grade(lab, sentences(), n_resamples=50, ci=0.95, seed=42).set_index(["scorer", "metric"])
    assert res.loc[("finbert", "accuracy"), "value"] == 0.75                # NVDA's sentence is wrong
    assert res.loc[("finbert", "recall_negative"), "value"] == 0.5
    assert res.loc[("always_neutral", "accuracy"), "value"] == 0.25
    assert (res["n"] == 4).all() and (res["ci_low"] <= res["value"]).all() and (res["value"] <= res["ci_high"]).all()
    conf = wiki_gold.confusion(lab, sentences())
    assert conf.loc["negative", "positive"] == 1 and conf.to_numpy().sum() == 4


def test_grade_leaves_out_skips_and_blanks_and_rejects_unknown_labels():
    lab = labelled(["s", "", "u", "p"])
    res = wiki_gold.grade(lab, sentences(), n_resamples=10, ci=0.95, seed=42)
    assert (res["n"] == 2).all()
    with pytest.raises(ValueError, match="unknown labels"):
        wiki_gold.grade(labelled(["x", "", "", ""]), sentences(), n_resamples=10, ci=0.95, seed=42)
