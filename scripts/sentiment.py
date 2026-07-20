"""Phase 2: sentiment analysis.

Two scorers are provided:
  - VADER (lexicon, social-media-tuned) as an interpretable baseline
  - a fine-tuned transformer (cardiffnlp/twitter-roberta-base-sentiment-latest)
    as the accuracy-oriented model

`evaluate` scores a hand-labeled gold sample (data/processed/gold_labels.json)
with both and reports macro-F1. The winning scorer is then applied to the full
processed corpus in `score_corpus`, producing data/processed/sentiment.csv.

Self-imposed acceptance bar: macro-F1 >= 0.65 on the gold sample before the
full-corpus pass is trusted for aggregate trend analysis.
"""

import json
import sys

from nltk.sentiment import SentimentIntensityAnalyzer
from sklearn.metrics import classification_report, f1_score

PROCESSED = "data/processed"
LABELS = ["negative", "neutral", "positive"]
VADER_THRESHOLD = 0.05  # standard compound-score cutoff for neutral band

_vader = None
_transformer = None


def vader_label(text):
    global _vader
    if _vader is None:
        _vader = SentimentIntensityAnalyzer()
    compound = _vader.polarity_scores(text)["compound"]
    if compound >= VADER_THRESHOLD:
        return "positive"
    if compound <= -VADER_THRESHOLD:
        return "negative"
    return "neutral"


def _load_transformer():
    global _transformer
    if _transformer is None:
        from transformers import pipeline

        _transformer = pipeline(
            "sentiment-analysis",
            model="cardiffnlp/twitter-roberta-base-sentiment-latest",
            truncation=True,
            max_length=512,
            top_k=None,
        )
    return _transformer


# The transformer emits label_0/1/2 -> negative/neutral/positive
_TRANSFORMER_MAP = {
    "negative": "negative", "neutral": "neutral", "positive": "positive",
    "label_0": "negative", "label_1": "neutral", "label_2": "positive",
    "LABEL_0": "negative", "LABEL_1": "neutral", "LABEL_2": "positive",
}


def transformer_labels(texts, batch_size=32):
    clf = _load_transformer()
    out = []
    for i in range(0, len(texts), batch_size):
        batch = [t[:2000] for t in texts[i:i + batch_size]]
        for result in clf(batch):
            best = max(result, key=lambda r: r["score"])
            out.append(_TRANSFORMER_MAP[best["label"]])
    return out


def load_gold():
    with open(f"{PROCESSED}/gold_labels.json", encoding="utf-8") as f:
        gold = json.load(f)
    texts = {}
    with open(f"{PROCESSED}/items.jsonl", encoding="utf-8") as f:
        for line in f:
            it = json.loads(line)
            if it["item_id"] in gold:
                texts[it["item_id"]] = it["text_clean"]
    ids = [i for i in gold if i in texts]
    return ids, [texts[i] for i in ids], [gold[i] for i in ids]


def score_corpus():
    import csv

    clf = _load_transformer()
    items = []
    with open(f"{PROCESSED}/items.jsonl", encoding="utf-8") as f:
        for line in f:
            items.append(json.loads(line))

    texts = [it["text_clean"][:2000] for it in items]
    batch_size = 32
    rows = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        for it, result in zip(items[i:i + batch_size], clf(batch)):
            probs = {_TRANSFORMER_MAP[r["label"]]: r["score"] for r in result}
            label = max(probs, key=probs.get)
            # signed polarity in [-1, 1]: positive mass minus negative mass
            net = probs["positive"] - probs["negative"]
            rows.append({
                "item_id": it["item_id"],
                "type": it["type"],
                "subreddit": it["subreddit"],
                "window": it["window"],
                "score": it.get("score"),
                "sentiment": label,
                "p_negative": round(probs["negative"], 4),
                "p_neutral": round(probs["neutral"], 4),
                "p_positive": round(probs["positive"], 4),
                "net_sentiment": round(net, 4),
            })
        if (i // batch_size) % 20 == 0:
            print(f"  scored {min(i + batch_size, len(texts))}/{len(texts)}", flush=True)

    fields = ["item_id", "type", "subreddit", "window", "score", "sentiment",
              "p_negative", "p_neutral", "p_positive", "net_sentiment"]
    with open(f"{PROCESSED}/sentiment.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} scored items to {PROCESSED}/sentiment.csv")


def evaluate():
    ids, texts, y_true = load_gold()
    print(f"Gold sample: {len(ids)} items")
    print(f"Distribution: " + ", ".join(
        f"{lab}={y_true.count(lab)}" for lab in LABELS) + "\n")

    y_vader = [vader_label(t) for t in texts]
    f1_vader = f1_score(y_true, y_vader, labels=LABELS, average="macro", zero_division=0)
    print("=== VADER ===")
    print(classification_report(y_true, y_vader, labels=LABELS, zero_division=0))
    print(f"Macro-F1: {f1_vader:.3f}\n")

    print("=== Transformer (twitter-roberta) — loading model... ===")
    y_tr = transformer_labels(texts)
    f1_tr = f1_score(y_true, y_tr, labels=LABELS, average="macro", zero_division=0)
    print(classification_report(y_true, y_tr, labels=LABELS, zero_division=0))
    print(f"Macro-F1: {f1_tr:.3f}\n")

    winner = "transformer" if f1_tr >= f1_vader else "vader"
    best_f1 = max(f1_tr, f1_vader)
    print(f"Winner: {winner} (macro-F1 {best_f1:.3f})")
    print(f"Threshold 0.65: {'PASS' if best_f1 >= 0.65 else 'FAIL'}")
    return winner, best_f1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "evaluate"
    if cmd == "evaluate":
        evaluate()
    elif cmd == "score":
        score_corpus()
