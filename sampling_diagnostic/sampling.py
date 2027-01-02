"""Deterministic time-stratified selection and coverage metadata (stdlib only).

A record is a dict with a non-empty string "id" and an integer "created_utc".
Selection reads only those two fields, so no label or score can steer it.
"""

import collections
import datetime as dt
import hashlib
import json

LIMITS = [
    "Coverage is relative to the records supplied. Items deleted, never archived or never "
    "collected are invisible here.",
    "An empty bin cannot tell 'nothing was posted' from 'nothing was collected'.",
    "Balance is over time only: not topic, author, thread, score or subreddit, and it says "
    "nothing about people who do not post.",
    "Duplicates are matched by id only. Reposts and cross-posts under new ids are not detected.",
    "Time-stratified selection mixes early and late records. It is not a train/test split: "
    "split by time (and by thread) first, then sample inside each side.",
    "Weighted estimates use bin counts from the supplied records. A collector that stops early "
    "does not know those counts.",
]


def _rank(seed, *parts):
    return hashlib.sha256(json.dumps([seed, *parts]).encode("utf-8")).hexdigest()


def _iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_int(value):
    return type(value) is int


def _validate_window(start, end):
    if not (_is_int(start) and _is_int(end)):
        raise ValueError("start and end must be integers")
    if end <= start:
        raise ValueError("end must be after start")


def _validate_edges(edges):
    if not isinstance(edges, (list, tuple)) or len(edges) < 2:
        raise ValueError("edges must be a sequence of at least two integers")
    if any(not _is_int(e) for e in edges):
        raise ValueError("edges must contain only integers")
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise ValueError("edges must be strictly increasing")


def _validate_record_keys(record):
    if not isinstance(record, dict):
        raise ValueError("records must be dicts")
    rid, ts = record.get("id"), record.get("created_utc")
    if not (isinstance(rid, str) and rid and _is_int(ts)):
        raise ValueError("each record must have a non-empty string id and an integer created_utc")
    return rid, ts


def _validate_chosen(frame, chosen, edges):
    """Validate frame and edges, and require chosen to be a duplicate-free subset of frame."""
    bins = split_bins(frame, edges)
    frame_by_id = {}
    for r in frame:
        rid = r["id"]
        if rid in frame_by_id:
            raise ValueError("frame contains duplicate record ids")
        frame_by_id[rid] = r
    picked = set()
    matched = []
    for r in chosen:
        rid, ts = _validate_record_keys(r)
        if rid in picked:
            raise ValueError("chosen contains duplicate record ids")
        if rid not in frame_by_id or frame_by_id[rid]["created_utc"] != ts:
            raise ValueError("chosen contains a record not in frame")
        picked.add(rid)
        matched.append(frame_by_id[rid])
    return bins, picked, matched


def prepare(records, start, end):
    """Return (frame, counts). The frame is valid, unique, in [start, end), in time order.

    Identical repeats of an id collapse to one. An id whose repeats disagree is
    dropped entirely, so the result does not depend on which copy came first.
    Selection reads only id and created_utc, whereas conflict detection compares
    the full JSON-serialized record.
    """
    _validate_window(start, end)
    versions = collections.defaultdict(collections.Counter)
    invalid = 0
    for r in records:
        rid, ts = r.get("id"), r.get("created_utc")
        if not (isinstance(rid, str) and rid and type(ts) is int):
            invalid += 1
            continue
        versions[rid][json.dumps(r, sort_keys=True)] += 1

    frame, exact, conflicting_ids, conflicting_rows, outside = [], 0, 0, 0, 0
    for copies in versions.values():
        if len(copies) > 1:
            conflicting_ids += 1
            conflicting_rows += sum(copies.values())
            continue
        (blob, n), = copies.items()
        exact += n - 1
        record = json.loads(blob)
        if start <= record["created_utc"] < end:
            frame.append(record)
        else:
            outside += 1
    frame.sort(key=lambda r: (r["created_utc"], r["id"]))
    counts = {
        "input_rows": len(records),
        "invalid_rows": invalid,
        "exact_duplicate_rows": exact,
        "conflicting_ids": conflicting_ids,
        "conflicting_rows": conflicting_rows,
        "outside_window": outside,
        "frame": len(frame),
    }
    return frame, counts


def bin_edges(start, end, n_bins):
    """n_bins half-open bins whose widths differ by at most one second."""
    _validate_window(start, end)
    if not (_is_int(n_bins) and 1 <= n_bins <= end - start):
        raise ValueError("n_bins must be an integer between 1 and the window length in seconds")
    return [start + (end - start) * i // n_bins for i in range(n_bins + 1)]


def split_bins(frame, edges):
    _validate_edges(edges)
    bins = [[] for _ in edges[1:]]
    i = 0
    prev_ts = None
    for r in frame:  # frame is in time order
        _, ts = _validate_record_keys(r)
        if prev_ts is not None and ts < prev_ts:
            raise ValueError("frame must be sorted by created_utc")
        if not edges[0] <= ts < edges[-1]:
            raise ValueError("record created_utc is outside [edges[0], edges[-1])")
        prev_ts = ts
        while ts >= edges[i + 1]:
            i += 1
        bins[i].append(r)
    return bins


def opening_sample(frame, k):
    """The first k records by time: the rule the course collector applied to posts."""
    if not _is_int(k) or k < 0:
        raise ValueError("k must be a non-negative integer")
    return frame[:k]


def allocate(sizes, k, seed):
    """Equal allocation: one slot per bin in turn until k is used or bins run out.

    The turn order is a seeded hash, so a budget smaller than the number of bins
    does not fall back to the earliest ones.
    """
    sizes = list(sizes)
    if any(not _is_int(n) or n < 0 for n in sizes):
        raise ValueError("sizes must contain only non-negative integers")
    if not _is_int(k) or k < 0:
        raise ValueError("k must be a non-negative integer")
    quotas = [0] * len(sizes)
    order = sorted(range(len(sizes)), key=lambda i: _rank(seed, "bin", i))
    left = min(k, sum(sizes))
    while left:
        for i in order:
            if left and quotas[i] < sizes[i]:
                quotas[i] += 1
                left -= 1
    return quotas


def stratified_sample(frame, edges, k, seed):
    bins = split_bins(frame, edges)
    quotas = allocate([len(b) for b in bins], k, seed)
    chosen = []
    for members, quota in zip(bins, quotas):
        chosen += sorted(members, key=lambda r: _rank(seed, "id", r["id"]))[:quota]
    return sorted(chosen, key=lambda r: (r["created_utc"], r["id"]))


def coverage(frame, chosen, edges, sparse_below):
    """Per-bin and overall coverage of a selection drawn from the frame."""
    if not _is_int(sparse_below) or sparse_below < 0:
        raise ValueError("sparse_below must be a non-negative integer")
    split, picked, matched = _validate_chosen(frame, chosen, edges)
    bins = []
    for i, members in enumerate(split):
        n = len(members)
        bins.append({
            "bin": i,
            "start": _iso(edges[i]),
            "end_exclusive": _iso(edges[i + 1]),
            "available": n,
            "selected": sum(r["id"] in picked for r in members),
            "status": "empty" if n == 0 else "sparse" if n < sparse_below else "ok",
        })
    populated = [b for b in bins if b["available"]]
    reached = sum(b["available"] for b in populated if b["selected"])
    times = [r["created_utc"] for r in matched]
    return {
        "selected": len(matched),
        "bins": bins,
        "empty_bins": sum(b["status"] == "empty" for b in bins),
        "sparse_bins": sum(b["status"] == "sparse" for b in bins),
        "populated_bins": len(populated),
        "populated_bins_reached": sum(bool(b["selected"]) for b in populated),
        "frame_share_in_reached_bins": reached / len(frame) if frame else None,
        "first_selected": _iso(min(times)) if times else None,
        "last_selected": _iso(max(times)) if times else None,
        "window_span_share": (max(times) - min(times)) / (edges[-1] - edges[0]) if times else None,
    }


def share(records, field):
    return sum(bool(r[field]) for r in records) / len(records) if records else None


def weighted_share(frame, chosen, edges, field):
    """Bin shares of the selection, weighted by each bin's size in the frame.

    Bins with nothing selected are left out; check frame_share_in_reached_bins.
    """
    split, picked, _ = _validate_chosen(frame, chosen, edges)
    total = weight = 0
    for members in split:
        hit = [r for r in members if r["id"] in picked]
        if hit:
            total += len(members) * share(hit, field)
            weight += len(members)
    return total / weight if weight else None
