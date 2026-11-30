"""Hand-labelled ("gold") check of FinBERT on Wikipedia edit sentences (Week 4, James).

    python -m src.wiki_gold sample      # writes the blind sample for you to label
    python -m src.wiki_gold evaluate    # grades FinBERT against your labels

sample: a seeded random draw of `wikipedia.finetune.n_gold` sentences (seed `wikipedia.finetune.seed`) from
the test split (`wikipedia.split.test`), out of the 51-stock sentence table the strategies score. A sentence
repeated within one ticker-week counts once. The file holds no FinBERT output, so labelling is blind, and
it is never overwritten once written, so labels in it are never lost.

Fill its `label` column with p / n / u / s (or the full words), judging each sentence on its own:
  positive (p)  good news or a favourable fact about the company or its stock: growth, a win, praise
  negative (n)  bad news or an unfavourable fact: losses, lawsuits, fines, layoffs, recalls, criticism
  neutral  (u)  plain facts with no clear tone (history, products, people, places), or mixed with no lean
  skip     (s)  not about the company, not a real sentence (markup, a fragment), or not English
This is Joshua's Reddit sentiment rubric applied to one sentence. Skipped sentences are left out.

evaluate: accuracy, macro-F1 and per-class recall of FinBERT's labels against yours, each with a 95%
bootstrap interval over sentences (`wikipedia.bootstrap`), next to an always-"neutral" baseline (most
sentences are neutral, so accuracy alone flatters any scorer), plus the confusion matrix. Unlabelled rows
are left out and counted. Writes results/wikipedia/finbert_gold_eval.csv and finbert_gold_confusion.csv.
"""
import argparse
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, recall_score

from src import config
from src.wiki_pipeline import PROCESSED, ROOT

SENTENCES = PROCESSED / "edit_sentiment_sentences_research_strategy.csv"
SAMPLE = PROCESSED / "validation" / "wiki_gold_sample.csv"
RESULTS = ROOT / "results" / "wikipedia"
CLASSES = ["positive", "negative", "neutral"]
SHORT = {"p": "positive", "n": "negative", "u": "neutral", "s": "skip"}
KEY = ["ticker", "week", "sentence"]


def draw(sentences: pd.DataFrame, test: tuple, n: int, seed: int) -> pd.DataFrame:
    """The blind sample: `n` distinct ticker-week sentences from the test weeks, without FinBERT columns."""
    s = sentences.assign(week=pd.to_datetime(sentences["week"]))
    start, end = pd.Timestamp(test[0]), pd.Timestamp(test[1])
    s = s[(s["week"] >= start) & (s["week"] + pd.Timedelta(days=6) <= end)].drop_duplicates(KEY)
    out = s.sample(n=min(n, len(s)), random_state=seed)[KEY].reset_index(drop=True)
    out.insert(0, "item_id", [f"w{i + 1:03d}" for i in range(len(out))])
    return out.assign(week=out["week"].dt.strftime("%Y-%m-%d"), label="", note="")


def normalise(label) -> str:
    """'p' / 'Positive ' / NaN -> 'positive' / 'positive' / ''."""
    s = "" if pd.isna(label) else str(label).strip().lower()
    return SHORT.get(s, s)


def metrics(truth: np.ndarray, pred: np.ndarray) -> dict:
    """Accuracy, macro-F1 over the three classes, and each class's recall."""
    rec = recall_score(truth, pred, labels=CLASSES, average=None, zero_division=0)
    return {"accuracy": accuracy_score(truth, pred),
            "macro_f1": f1_score(truth, pred, labels=CLASSES, average="macro", zero_division=0),
            **{f"recall_{c}": r for c, r in zip(CLASSES, rec)}}


def grade(labelled: pd.DataFrame, sentences: pd.DataFrame, n_resamples: int, ci: float, seed: int) -> pd.DataFrame:
    """FinBERT and the always-neutral baseline against the hand labels, with bootstrap intervals."""
    finbert = sentences.assign(week=pd.to_datetime(sentences["week"]).dt.strftime("%Y-%m-%d"))
    df = labelled.assign(label=labelled["label"].map(normalise)).merge(
        finbert.drop_duplicates(KEY)[[*KEY, "label"]].rename(columns={"label": "finbert"}), on=KEY, how="left")
    bad = set(df["label"]) - {*CLASSES, "skip", ""}
    if bad:
        raise ValueError(f"unknown labels {sorted(bad)}: use p / n / u / s")
    if df.loc[df["label"] != "", "finbert"].isna().any():
        raise ValueError("a labelled sentence is not in the sentence table: was the sample edited?")
    df = df[df["label"].isin(CLASSES)]
    truth, scorers = df["label"].to_numpy(), {"finbert": df["finbert"].to_numpy(),
                                               "always_neutral": np.full(len(df), "neutral", dtype=object)}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(df), size=(n_resamples, len(df)))
    lo, hi = (1 - ci) / 2, 1 - (1 - ci) / 2
    rows = []
    for name, pred in scorers.items():
        boot = pd.DataFrame([metrics(truth[i], pred[i]) for i in idx])
        for m, v in metrics(truth, pred).items():
            rows.append({"scorer": name, "metric": m, "value": v, "ci_low": boot[m].quantile(lo),
                         "ci_high": boot[m].quantile(hi), "n": len(df)})
    return pd.DataFrame(rows)


def confusion(labelled: pd.DataFrame, sentences: pd.DataFrame) -> pd.DataFrame:
    """Counts of (your label, FinBERT's label) over the labelled, non-skipped sentences."""
    finbert = sentences.assign(week=pd.to_datetime(sentences["week"]).dt.strftime("%Y-%m-%d"))
    df = labelled.assign(label=labelled["label"].map(normalise)).merge(
        finbert.drop_duplicates(KEY)[[*KEY, "label"]].rename(columns={"label": "finbert"}), on=KEY)
    df = df[df["label"].isin(CLASSES)]
    return pd.crosstab(df["label"], df["finbert"]).reindex(index=CLASSES, columns=CLASSES, fill_value=0)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("step", choices=["sample", "evaluate"])
    a = p.parse_args(argv)
    cfg = config.load()["wikipedia"]
    sentences = pd.read_csv(SENTENCES)
    if a.step == "sample":
        if SAMPLE.exists():
            sys.exit(f"{SAMPLE} already exists; it is never overwritten (it may hold your labels)")
        SAMPLE.parent.mkdir(parents=True, exist_ok=True)
        out = draw(sentences, cfg["split"]["test"], cfg["finetune"]["n_gold"], cfg["finetune"]["seed"])
        out.to_csv(SAMPLE, index=False)
        print(f"wrote {len(out)} sentences to {SAMPLE}")
        return
    labelled = pd.read_csv(SAMPLE, dtype=str, keep_default_na=False)
    done = labelled["label"].map(normalise) != ""
    print(f"{done.sum()} of {len(labelled)} labelled")
    boot = cfg["bootstrap"]
    res = grade(labelled, sentences, boot["n_resamples"], boot["ci"], boot["seed"])
    conf = confusion(labelled, sentences)
    RESULTS.mkdir(parents=True, exist_ok=True)
    res.to_csv(RESULTS / "finbert_gold_eval.csv", index=False)
    conf.to_csv(RESULTS / "finbert_gold_confusion.csv")
    print(res.round(3).to_string(index=False))
    print("\nrows: your label, columns: FinBERT\n" + conf.to_string())


if __name__ == "__main__":
    main()
