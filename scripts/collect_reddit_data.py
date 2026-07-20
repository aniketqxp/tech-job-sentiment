"""Collect posts and top-level comments from r/cscareerquestions and r/csMajors
via the Arctic Shift API (https://arctic-shift.photon-reddit.com), used in place
of the official Reddit API after Reddit for Researchers access was denied.
"""

import json
import os
import time

import requests

BASE_URL = "https://arctic-shift.photon-reddit.com/api"
USER_AGENT = "tech-job-sentiment-research/0.1 (INFO5708 course project)"

SUBREDDITS = ["cscareerquestions", "csMajors"]
WINDOWS = [
    ("2024Q1", "2024-01-01", "2024-04-01"),
    ("2024Q2", "2024-04-01", "2024-07-01"),
    ("2024Q3", "2024-07-01", "2024-10-01"),
    ("2024Q4", "2024-10-01", "2025-01-01"),
    ("2025Q1", "2025-01-01", "2025-04-01"),
    ("2025Q2", "2025-04-01", "2025-07-01"),
    ("2025Q3", "2025-07-01", "2025-10-01"),
    ("2025Q4", "2025-10-01", "2026-01-01"),
    ("2026Q1", "2026-01-01", "2026-04-01"),
    ("2026Q2", "2026-04-01", "2026-07-01"),
]

# Overcollection pass: pull well beyond the proposal's 200-400/window floor
# so filtering/sampling happens downstream in preprocessing, not at collection time.
TARGET_POSTS_PER_WINDOW = 200
MAX_TOP_LEVEL_COMMENTS_PER_POST = 20

POST_FIELDS = "id,title,selftext,author,created_utc,score,num_comments,link_flair_text,subreddit,over_18"
COMMENT_FIELDS = "id,body,author,created_utc,score,link_id,parent_id,subreddit"

OUTPUT_DIR = "data/raw"
REQUEST_DELAY_SECONDS = 0.5
MAX_RETRIES = 3


def _get(endpoint, params):
    last_payload = None
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(
                f"{BASE_URL}{endpoint}",
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            last_payload = str(exc)
            time.sleep(REQUEST_DELAY_SECONDS * (attempt + 1))
            continue
        if payload.get("error"):
            last_payload = payload["error"]
            time.sleep(REQUEST_DELAY_SECONDS * (attempt + 1))
            continue
        return payload["data"]
    raise RuntimeError(f"{endpoint} failed after {MAX_RETRIES} attempts: {last_payload}")


def fetch_posts(subreddit, after, before, target_count):
    posts = []
    cursor = after
    while len(posts) < target_count:
        batch = _get(
            "/posts/search",
            {
                "subreddit": subreddit,
                "after": cursor,
                "before": before,
                "sort": "asc",
                "limit": 100,
                "fields": POST_FIELDS,
            },
        )
        if not batch:
            break
        posts.extend(batch)
        cursor = batch[-1]["created_utc"] + 1
        time.sleep(REQUEST_DELAY_SECONDS)
    return posts[:target_count]


def fetch_top_level_comments(post_id, limit):
    comments = _get(
        "/comments/search",
        {
            "link_id": post_id,
            "parent_id": "",
            "limit": limit,
            "fields": COMMENT_FIELDS,
        },
    )
    time.sleep(REQUEST_DELAY_SECONDS)
    return comments or []


def collect_window(subreddit, after, before):
    posts = fetch_posts(subreddit, after, before, TARGET_POSTS_PER_WINDOW)
    comments = []
    for post in posts:
        try:
            comments.extend(
                fetch_top_level_comments(f"t3_{post['id']}", MAX_TOP_LEVEL_COMMENTS_PER_POST)
            )
        except RuntimeError as exc:
            print(f"  skipping comments for post {post['id']}: {exc}")
    return posts, comments


def save_json(records, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


def main():
    for subreddit in SUBREDDITS:
        for window_name, after, before in WINDOWS:
            posts_path = f"{OUTPUT_DIR}/{subreddit}_{window_name}_posts.json"
            comments_path = f"{OUTPUT_DIR}/{subreddit}_{window_name}_comments.json"
            if os.path.exists(posts_path) and os.path.exists(comments_path):
                print(f"Skipping r/{subreddit} {window_name}, already collected")
                continue
            print(f"Collecting r/{subreddit} {window_name} ({after} to {before})")
            try:
                posts, comments = collect_window(subreddit, after, before)
            except RuntimeError as exc:
                print(f"  FAILED r/{subreddit} {window_name}: {exc}")
                continue
            save_json(posts, posts_path)
            save_json(comments, comments_path)
            print(f"  {len(posts)} posts, {len(comments)} top-level comments")


if __name__ == "__main__":
    main()
