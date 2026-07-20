"""Clean and normalize the raw Reddit dataset collected by collect_reddit_data.py.

Pipeline: merge posts+comments -> drop bot/removed content -> dedupe ->
language filter -> normalize text -> tokenize/lemmatize for topic modeling.
Produces data/processed/items.jsonl (full records) and items.csv (flat,
no token lists) plus a preprocessing_report.txt documenting drop counts
at each stage, per the Week 8 "document preprocessing decisions" deliverable.
"""

import csv
import glob
import html
import json
import os
import re

from langdetect import DetectorFactory, LangDetectException, detect
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer

DetectorFactory.seed = 0  # deterministic langdetect output

RAW_DIR = "data/raw"
OUTPUT_DIR = "data/processed"
REMOVED_MARKERS = {"[removed]", "[deleted]"}
BOT_AUTHORS = {"AutoModerator"}
MIN_CHARS_FOR_LANG_DETECT = 20
EXTRA_STOPWORDS = {"amp", "www", "http", "https", "com", "nbsp"}

STOP_WORDS = set(stopwords.words("english")) | EXTRA_STOPWORDS
LEMMATIZER = WordNetLemmatizer()

URL_RE = re.compile(r"http\S+|www\.\S+")
CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`([^`]*)`")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
ITALIC_RE = re.compile(r"\*([^*]+)\*")
STRIKE_RE = re.compile(r"~~([^~]+)~~")
QUOTE_RE = re.compile(r"^>\s?", re.MULTILINE)
WHITESPACE_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[a-zA-Z']+")


def load_raw_items():
    items = []
    for path in sorted(glob.glob(f"{RAW_DIR}/*_posts.json")):
        subreddit, window = os.path.basename(path).replace("_posts.json", "").split("_", 1)
        with open(path, encoding="utf-8") as f:
            for post in json.load(f):
                selftext = post.get("selftext", "")
                body_present = selftext not in REMOVED_MARKERS and selftext != ""
                text_raw = f"{post['title']}\n\n{selftext}" if body_present else post["title"]
                items.append(
                    {
                        "item_id": f"t3_{post['id']}",
                        "type": "post",
                        "subreddit": subreddit,
                        "window": window,
                        "author": post.get("author"),
                        "created_utc": post.get("created_utc"),
                        "score": post.get("score"),
                        "num_comments": post.get("num_comments"),
                        "link_flair_text": post.get("link_flair_text"),
                        "text_raw": text_raw,
                    }
                )
    for path in sorted(glob.glob(f"{RAW_DIR}/*_comments.json")):
        subreddit, window = os.path.basename(path).replace("_comments.json", "").split("_", 1)
        with open(path, encoding="utf-8") as f:
            for comment in json.load(f):
                items.append(
                    {
                        "item_id": f"t1_{comment['id']}",
                        "type": "comment",
                        "subreddit": subreddit,
                        "window": window,
                        "author": comment.get("author"),
                        "created_utc": comment.get("created_utc"),
                        "score": comment.get("score"),
                        "link_id": comment.get("link_id"),
                        "text_raw": comment.get("body", ""),
                    }
                )
    return items


def normalize_text(text):
    text = html.unescape(text)
    text = URL_RE.sub(" ", text)
    text = CODE_BLOCK_RE.sub(" ", text)
    text = INLINE_CODE_RE.sub(r"\1", text)
    text = BOLD_RE.sub(r"\1", text)
    text = ITALIC_RE.sub(r"\1", text)
    text = STRIKE_RE.sub(r"\1", text)
    text = QUOTE_RE.sub("", text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    return text


def tokenize(text_clean):
    # Skip lemmatizing tokens of length <= 3: WordNetLemmatizer's fallback
    # heuristic for words it doesn't recognize naively strips a trailing "s",
    # which mangles short domain acronyms it has no entry for (cs -> c, ds ->
    # d, os -> o, ios -> io). Longer words lemmatize correctly either way.
    tokens = TOKEN_RE.findall(text_clean.lower())
    return [
        LEMMATIZER.lemmatize(t) if len(t) > 3 else t
        for t in tokens
        if t not in STOP_WORDS and len(t) > 1
    ]


def is_english(text_clean):
    if len(text_clean) < MIN_CHARS_FOR_LANG_DETECT:
        return True  # too short to reliably judge; assume English (subreddits are English-default)
    try:
        return detect(text_clean) == "en"
    except LangDetectException:
        return False


def preprocess(items):
    report = {"input": len(items)}

    items = [it for it in items if it["author"] not in BOT_AUTHORS]
    report["after_bot_filter"] = len(items)

    items = [it for it in items if it["text_raw"] not in REMOVED_MARKERS and it["text_raw"].strip() != ""]
    report["after_removed_filter"] = len(items)

    seen_ids = set()
    deduped = []
    for it in items:
        if it["item_id"] in seen_ids:
            continue
        seen_ids.add(it["item_id"])
        deduped.append(it)
    items = deduped
    report["after_id_dedup"] = len(items)

    seen_text = set()
    deduped = []
    for it in items:
        key = (it["subreddit"], it["type"], it["text_raw"].strip().lower())
        if key in seen_text:
            continue
        seen_text.add(key)
        deduped.append(it)
    items = deduped
    report["after_text_dedup"] = len(items)

    for it in items:
        it["text_clean"] = normalize_text(it["text_raw"])

    items = [it for it in items if is_english(it["text_clean"])]
    report["after_language_filter"] = len(items)

    for it in items:
        it["tokens"] = tokenize(it["text_clean"])

    items = [it for it in items if it["tokens"]]
    report["after_empty_token_filter"] = len(items)

    return items, report


def save_outputs(items, report):
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(f"{OUTPUT_DIR}/items.jsonl", "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")

    csv_fields = [
        "item_id", "type", "subreddit", "window", "author", "created_utc",
        "score", "num_comments", "link_flair_text", "link_id", "text_clean",
    ]
    with open(f"{OUTPUT_DIR}/items.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(items)

    with open(f"{OUTPUT_DIR}/preprocessing_report.txt", "w", encoding="utf-8") as f:
        f.write("Preprocessing pipeline report\n")
        f.write("==============================\n\n")
        stages = [
            ("Raw items loaded (posts + comments)", "input"),
            ("After bot/AutoModerator filter", "after_bot_filter"),
            ("After removed/deleted/empty content filter", "after_removed_filter"),
            ("After ID-based dedup", "after_id_dedup"),
            ("After exact-text dedup", "after_text_dedup"),
            ("After language filter (English only)", "after_language_filter"),
            ("After empty-token filter", "after_empty_token_filter"),
        ]
        prev = report["input"]
        for label, key in stages:
            count = report[key]
            dropped = prev - count if key != "input" else 0
            f.write(f"{label}: {count}" + (f" (-{dropped})\n" if key != "input" else "\n"))
            prev = count


def main():
    items = load_raw_items()
    items, report = preprocess(items)
    save_outputs(items, report)
    print(f"Final dataset: {len(items)} items")
    for k, v in report.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
