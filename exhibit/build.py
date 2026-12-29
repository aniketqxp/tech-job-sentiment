"""Build the offline exhibit from saved records only (stdlib; no models, no network).

    python exhibit/build.py --source <checkout that holds the untracked data files>

Writes exhibit/data.json and exhibit/index.html. Only aggregates are written:
no item IDs, authors or post text.
"""

import argparse
import collections
import csv
import datetime as dt
import glob
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
LABELS = ["negative", "neutral", "positive"]
SUBS = ["cscareerquestions", "csMajors"]
INPUTS = [
    "scripts/items.csv", "scripts/sentiment.csv", "scripts/topic_assignments.csv",
    "scripts/gold_labels.json", "scripts/all_posts.csv", "scripts/all_comments.csv",
    "scripts/project_Shinde_Itua.ipynb",
    "data/processed/items.csv", "data/processed/sentiment.csv",
]


def rows(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def by_id(records):
    out = {r["item_id"]: r for r in records}
    if len(out) != len(records):
        raise SystemExit("duplicate item_id in a saved file")
    return out


def raw_ids(root):
    """Item IDs for each of the two raw inputs: per-window JSON and merged CSV."""
    from_json, from_csv = set(), set()
    for path in glob.glob(os.path.join(root, "data/raw/*.json")):
        prefix = {"posts": "t3_", "comments": "t1_"}[path.rsplit("_", 1)[1][:-5]]
        with open(path, encoding="utf-8") as f:
            from_json.update(prefix + r["id"] for r in json.load(f))
    for rel, prefix in (("scripts/all_posts.csv", "t3_"), ("scripts/all_comments.csv", "t1_")):
        from_csv.update(prefix + r["id"] for r in rows(root, rel))
    return from_json, from_csv


def reconcile(root, items_b, sent_b):
    items_a = by_id(rows(root, "data/processed/items.csv"))
    sent_a = by_id(rows(root, "data/processed/sentiment.csv"))
    from_json, from_csv = raw_ids(root)
    a, b = set(items_a), set(items_b)
    shared = a & b
    only_a, only_b = a - b, b - a
    # The explanation is only valid if every differing item traces to the raw inputs.
    if not (only_b <= from_csv - from_json and only_a <= from_json - from_csv):
        raise SystemExit("count difference is NOT explained by the raw inputs")

    def cells(ids, source):
        c = collections.Counter(
            (source[i]["subreddit"], source[i]["window"], source[i]["type"]) for i in ids)
        return [{"subreddit": s, "window": w, "type": t, "n": n}
                for (s, w, t), n in sorted(c.items())]

    return {
        "submitted": {"clean": len(b), "raw": len(from_csv)},
        "earlier": {"clean": len(a), "raw": len(from_json)},
        "shared": len(shared),
        "only_submitted": len(only_b),
        "only_earlier": len(only_a),
        "raw_only_submitted": len(from_csv - from_json),
        "raw_only_earlier": len(from_json - from_csv),
        "only_submitted_cells": cells(only_b, items_b),
        "only_earlier_cells": cells(only_a, items_a),
        "shared_text_differences": sum(
            items_a[i]["text_clean"] != items_b[i]["text_clean"] for i in shared),
        "shared_label_differences": sum(
            sent_a[i]["sentiment"] != sent_b[i]["sentiment"] for i in shared),
    }


def score(gold, pred):
    matrix = [[sum(gold[i] == t and pred[i] == p for i in gold) for p in LABELS]
              for t in LABELS]
    classes = []
    for k, label in enumerate(LABELS):
        hit = matrix[k][k]
        support = sum(matrix[k])
        predicted = sum(r[k] for r in matrix)
        classes.append({
            "label": label, "hit": hit, "support": support, "predicted": predicted,
            "precision": hit / predicted if predicted else 0.0,
            "recall": hit / support if support else 0.0,
            "f1": 2 * hit / (support + predicted) if support + predicted else 0.0,
        })
    return {
        "matrix": matrix, "classes": classes, "n": len(gold),
        "correct": sum(matrix[k][k] for k in range(3)),
        "macro_f1": sum(c["f1"] for c in classes) / 3,
    }


def notebook_facts(root):
    """Saved outputs of the submitted notebook: printed macro-F1s and theme words."""
    with open(os.path.join(root, "scripts/project_Shinde_Itua.ipynb"), encoding="utf-8") as f:
        nb = json.load(f)
    out = "".join("".join(o.get("text", [])) for c in nb["cells"]
                  for o in c.get("outputs", []))
    printed = [float(x) for x in re.findall(r"^Macro-F1: ([\d.]+)", out, re.M)]
    words = {int(k): v.strip().split(", ")
             for k, v in re.findall(r"^Theme (\d): (.+)$", out, re.M)}
    return printed, words


def window_days(root):
    """Days between first and last collected post, per subreddit and quarter."""
    stamps = collections.defaultdict(list)
    for r in rows(root, "scripts/all_posts.csv"):
        stamps[(r["subreddit"], r["window"][-6:])].append(float(r["created_utc"]))

    def day(t):
        return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d")

    return [{"subreddit": s, "window": w, "posts": len(v), "first": day(min(v)),
             "last": day(max(v)), "days": round((max(v) - min(v)) / 86400, 1)}
            for (s, w), v in sorted(stamps.items())]


def build_data(root):
    missing = [p for p in INPUTS if not os.path.isfile(os.path.join(root, p))]
    if missing or not glob.glob(os.path.join(root, "data/raw/*.json")):
        raise SystemExit(f"missing saved artifacts: {missing or ['data/raw/*.json']}")

    items = by_id(rows(root, "scripts/items.csv"))
    sent = by_id(rows(root, "scripts/sentiment.csv"))
    if set(items) != set(sent):
        raise SystemExit("items.csv and sentiment.csv cover different items")
    with open(os.path.join(root, "scripts/gold_labels.json"), encoding="utf-8") as f:
        gold = json.load(f)
    if set(gold) - set(sent):
        raise SystemExit("gold items without saved predictions")

    metrics = {
        "roberta": score(gold, {i: sent[i]["sentiment"] for i in gold}),
        "vader": score(gold, {i: sent[i]["vader_label"] for i in gold}),
    }
    printed, words = notebook_facts(root)
    recomputed = [round(metrics["vader"]["macro_f1"], 3), round(metrics["roberta"]["macro_f1"], 3)]
    if printed != recomputed:
        raise SystemExit(f"notebook macro-F1 {printed} != recomputed {recomputed}")

    windows = sorted({r["window"] for r in sent.values()})
    sentiment = []
    for s in SUBS:
        for w in windows:
            group = [r for r in sent.values() if r["subreddit"] == s and r["window"] == w]
            c = collections.Counter(r["sentiment"] for r in group)
            sentiment.append({"subreddit": s, "window": w, "n": len(group),
                              **{k: c[k] for k in LABELS}})

    topic_rows = rows(root, "scripts/topic_assignments.csv")
    if not {r["item_id"] for r in topic_rows} <= set(items):
        raise SystemExit("topic assignments refer to unknown items")
    topic_names = {int(r["topic_id"]): r["topic_label"] for r in topic_rows}
    topic_counts = collections.Counter(
        (r["subreddit"], r["window"], int(r["topic_id"])) for r in topic_rows)

    gold_cells = collections.Counter((items[i]["subreddit"], items[i]["type"]) for i in gold)
    gold_windows = collections.Counter(items[i]["window"] for i in gold)

    hashes = {}
    for rel in INPUTS:
        with open(os.path.join(root, rel), "rb") as f:
            hashes[rel] = hashlib.sha256(f.read()).hexdigest()

    return {
        "windows": windows,
        "subreddits": SUBS,
        "items": {
            "total": len(items),
            "posts": sum(r["type"] == "post" for r in items.values()),
            "comments": sum(r["type"] == "comment" for r in items.values()),
        },
        "coverage": window_days(root),
        "sentiment": sentiment,
        "corpus_labels": {
            "roberta": {k: sum(r["sentiment"] == k for r in sent.values()) for k in LABELS},
            "vader": {k: sum(r["vader_label"] == k for r in sent.values()) for k in LABELS},
        },
        "topics": {
            "n": len(topic_rows),
            "names": [topic_names[k] for k in sorted(topic_names)],
            "words": [words[k] for k in sorted(words)],
            "counts": [{"subreddit": s, "window": w,
                        "by_topic": [topic_counts[(s, w, k)] for k in sorted(topic_names)]}
                       for s in SUBS for w in windows],
        },
        "gold": {
            "n": len(gold),
            "cells": [{"subreddit": s, "type": t, "n": n}
                      for (s, t), n in sorted(gold_cells.items())],
            "per_window": [gold_windows[w] for w in windows],
        },
        "metrics": metrics,
        "reconciliation": reconcile(root, items, sent),
        "input_sha256": hashes,
    }


def render(data):
    with open(os.path.join(HERE, "template.html"), encoding="utf-8") as f:
        template = f.read()
    blob = json.dumps(data, separators=(",", ":"), sort_keys=True).replace("<", "\\u003c")
    return template.replace("__DATA__", blob)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--out", default=HERE)
    args = parser.parse_args()
    data = build_data(args.source)
    for name, text in (("data.json", json.dumps(data, indent=1, sort_keys=True) + "\n"),
                       ("index.html", render(data))):
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(f"items={data['items']['total']} gold={data['gold']['n']} "
          f"roberta={data['metrics']['roberta']['macro_f1']:.3f} "
          f"vader={data['metrics']['vader']['macro_f1']:.3f}")


if __name__ == "__main__":
    main()
