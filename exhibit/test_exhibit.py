"""Parity and privacy checks. Needs the saved records:

    EXHIBIT_SOURCE=<checkout with data files> python -m unittest discover -s exhibit -v

The metric and count checks below deliberately do not reuse build.py's functions.
"""

import collections
import csv
import json
import os
import re
import tempfile
import unittest
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.environ.get("EXHIBIT_SOURCE")
csv.field_size_limit(10**9)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


class Committed(unittest.TestCase):
    """Checks that run without the private records."""

    def setUp(self):
        self.data = json.loads(read(os.path.join(HERE, "data.json")))
        self.page = read(os.path.join(HERE, "index.html"))

    def test_embedded_data_matches_json(self):
        blob = re.search(r'id="data">(.*?)</script>', self.page, re.S).group(1)
        self.assertEqual(json.loads(blob), self.data)

    def test_offline_and_no_identifiers(self):
        self.assertNotRegex(self.page, r"https?://|\bsrc=|<link|fetch\(|XMLHttpRequest")
        self.assertNotRegex(self.page + json.dumps(self.data), r"\bt[13]_[a-z0-9]{4,}")

    def test_totals_are_consistent(self):
        d = self.data
        self.assertEqual(sum(r["n"] for r in d["sentiment"]), d["items"]["total"])
        for r in d["sentiment"]:
            self.assertEqual(r["negative"] + r["neutral"] + r["positive"], r["n"])
        self.assertEqual(sum(sum(r["by_topic"]) for r in d["topics"]["counts"]), d["topics"]["n"])
        self.assertEqual(set(d["gold"]["per_window"]), {12})
        for m in d["metrics"].values():
            self.assertEqual(sum(map(sum, m["matrix"])), 120)
        r = d["reconciliation"]
        self.assertEqual(r["submitted"]["clean"], 16523)
        self.assertEqual(r["earlier"]["clean"], 16509)
        self.assertEqual(r["shared"] + r["only_submitted"], 16523)
        self.assertEqual(r["shared"] + r["only_earlier"], 16509)


@unittest.skipUnless(SOURCE, "EXHIBIT_SOURCE not set: parity with saved records NOT checked")
class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(read(os.path.join(HERE, "data.json")))

        def rows(rel):
            with open(os.path.join(SOURCE, rel), encoding="utf-8", newline="") as f:
                return list(csv.DictReader(f))

        cls.rows = staticmethod(rows)
        cls.sent = rows("scripts/sentiment.csv")
        cls.gold = json.loads(read(os.path.join(SOURCE, "scripts/gold_labels.json")))

    def test_macro_f1_and_confusion(self):
        preds = {r["item_id"]: r for r in self.sent}
        for name, column, expected in (("roberta", "sentiment", "0.737"),
                                       ("vader", "vader_label", "0.416")):
            pairs = collections.Counter(
                (truth, preds[i][column]) for i, truth in self.gold.items())
            labels = ["negative", "neutral", "positive"]
            f1 = []
            for k in labels:
                precision = pairs[k, k] / sum(pairs[t, k] for t in labels)
                recall = pairs[k, k] / sum(pairs[k, p] for p in labels)
                f1.append(2 * precision * recall / (precision + recall))
            self.assertEqual(f"{sum(f1) / 3:.3f}", expected)
            self.assertEqual(self.data["metrics"][name]["matrix"],
                             [[pairs[t, p] for p in labels] for t in labels])

    def test_time_and_topic_aggregates(self):
        counts = collections.Counter(
            (r["subreddit"], r["window"], r["sentiment"]) for r in self.sent)
        for r in self.data["sentiment"]:
            for k in ("negative", "neutral", "positive"):
                self.assertEqual(r[k], counts[r["subreddit"], r["window"], k])
        topics = collections.Counter(
            (r["subreddit"], r["window"], int(r["topic_id"]))
            for r in self.rows("scripts/topic_assignments.csv"))
        for r in self.data["topics"]["counts"]:
            self.assertEqual(r["by_topic"],
                             [topics[r["subreddit"], r["window"], k] for k in range(6)])

    def test_no_post_text_or_author_leaks(self):
        published = read(os.path.join(HERE, "index.html")) + read(os.path.join(HERE, "data.json"))
        flat = " ".join(re.findall(r"[a-z0-9']+", published.lower()))
        words = flat.split()
        shingles = {" ".join(words[i:i + 7]) for i in range(len(words) - 6)}
        items = self.rows("scripts/items.csv")
        for r in items:
            text = re.findall(r"[a-z0-9']+", r["text_clean"].lower())
            for i in range(len(text) - 6):
                self.assertNotIn(" ".join(text[i:i + 7]), shingles, "post text in output")
        # Usernames that are also ordinary words cannot be told apart, so only
        # distinctive ones (digit, underscore or hyphen) are searched for.
        tokens = set(re.findall(r"[A-Za-z0-9_-]+", published))
        authors = {r["author"] for r in items if re.search(r"[\d_-]", r["author"])}
        self.assertFalse(len(tokens & authors), "username in output")

    def test_rebuild_is_identical(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, "-B", os.path.join(HERE, "build.py"),
                            "--source", SOURCE, "--out", out], check=True, capture_output=True)
            for name in ("data.json", "index.html"):
                self.assertEqual(read(os.path.join(out, name)), read(os.path.join(HERE, name)), name)


if __name__ == "__main__":
    unittest.main()
