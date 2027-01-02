"""python -m unittest discover -s sampling_diagnostic -v"""

import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import report  # noqa: E402
import sampling as s  # noqa: E402


def rec(rid, ts, marker=False):
    return {"id": rid, "created_utc": ts, "marker": marker}


class Prepare(unittest.TestCase):
    def test_duplicates_invalid_and_window_edges(self):
        rows = [rec("a", 0), rec("a", 0), rec("a", 0), rec("b", 1), rec("b", 2),
                rec("c", 100), rec("d", -1), rec("e", 99),
                rec("", 3), rec("f", 3.5), rec("g", True), {"created_utc": 4}]
        frame, counts = s.prepare(rows, 0, 100)
        self.assertEqual([r["id"] for r in frame], ["a", "e"])
        self.assertEqual(counts, {
            "input_rows": 12, "invalid_rows": 4, "exact_duplicate_rows": 2,
            "conflicting_ids": 1, "conflicting_rows": 2, "outside_window": 2, "frame": 2})
        accounted = sum(v for k, v in counts.items() if k not in ("input_rows", "conflicting_ids"))
        self.assertEqual(accounted, counts["input_rows"])

    def test_bad_window_and_bins(self):
        with self.assertRaises(ValueError):
            s.prepare([], 5, 5)
        for n in (0, 11):
            with self.assertRaises(ValueError):
                s.bin_edges(0, 10, n)

    def test_bins_are_half_open_and_cover_the_window(self):
        edges = s.bin_edges(0, 10, 3)
        self.assertEqual(edges, [0, 3, 6, 10])
        bins = s.split_bins([rec(str(t), t) for t in (0, 2, 3, 6, 9)], edges)
        self.assertEqual([[r["created_utc"] for r in b] for b in bins], [[0, 2], [3], [6, 9]])


class Selection(unittest.TestCase):
    def setUp(self):
        self.edges = s.bin_edges(0, 400, 4)
        # bin 0 busy, bin 1 empty, bin 2 sparse, bin 3 moderate
        times = list(range(0, 90)) + [200, 201] + list(range(300, 320))
        self.rows = [rec(f"r{t}", t, t < 100) for t in times]
        self.frame, _ = s.prepare(self.rows, 0, 400)

    def test_allocation_redistributes_shortfall(self):
        self.assertEqual(s.allocate([90, 0, 2, 20], 30, 0), [14, 0, 2, 14])
        self.assertEqual(s.allocate([3, 0, 1], 99, 0), [3, 0, 1])
        self.assertEqual(s.allocate([0, 0], 5, 0), [0, 0])
        self.assertEqual(s.allocate([5, 5], 0, 0), [0, 0])

    def test_small_budget_is_not_pinned_to_early_bins(self):
        winners = {s.allocate([5] * 4, 1, seed).index(1) for seed in range(50)}
        self.assertEqual(winners, {0, 1, 2, 3})

    def test_input_order_does_not_matter(self):
        shuffled = self.rows[:]
        random.Random(1).shuffle(shuffled)
        frame, _ = s.prepare(shuffled, 0, 400)
        self.assertEqual(s.stratified_sample(frame, self.edges, 30, 7),
                         s.stratified_sample(self.frame, self.edges, 30, 7))

    def test_outcome_cannot_steer_selection(self):
        flipped = [dict(r, marker=not r["marker"]) for r in self.frame]
        ids = lambda rows: [r["id"] for r in s.stratified_sample(rows, self.edges, 30, 7)]
        self.assertEqual(ids(flipped), ids(self.frame))

    def test_coverage_metadata(self):
        chosen = s.stratified_sample(self.frame, self.edges, 30, 0)
        c = s.coverage(self.frame, chosen, self.edges, 5)
        self.assertEqual([b["status"] for b in c["bins"]], ["ok", "empty", "sparse", "ok"])
        self.assertEqual([b["selected"] for b in c["bins"]], [14, 0, 2, 14])
        self.assertEqual((c["selected"], c["populated_bins"], c["populated_bins_reached"]), (30, 3, 3))
        self.assertEqual(c["frame_share_in_reached_bins"], 1.0)
        early = s.coverage(self.frame, s.opening_sample(self.frame, 30), self.edges, 5)
        self.assertEqual(early["populated_bins_reached"], 1)
        self.assertAlmostEqual(early["frame_share_in_reached_bins"], 90 / 112)
        self.assertAlmostEqual(early["window_span_share"], 29 / 400)

    def test_weighting_and_full_budget(self):
        chosen = s.stratified_sample(self.frame, self.edges, 30, 0)
        self.assertAlmostEqual(s.weighted_share(self.frame, chosen, self.edges, "marker"), 90 / 112)
        self.assertAlmostEqual(s.share(chosen, "marker"), 14 / 30)
        self.assertEqual(s.stratified_sample(self.frame, self.edges, 999, 0), self.frame)

    def test_empty_frame(self):
        self.assertEqual(s.stratified_sample([], self.edges, 10, 0), [])
        c = s.coverage([], [], self.edges, 1)
        self.assertEqual((c["empty_bins"], c["frame_share_in_reached_bins"], c["first_selected"]),
                         (4, None, None))
        self.assertIsNone(s.weighted_share([], [], self.edges, "marker"))


class Contracts(unittest.TestCase):
    def setUp(self):
        self.edges = [0, 5, 10]
        self.frame = [rec("a", 1, True), rec("b", 8, False)]

    def test_window_and_bin_edges_require_integers(self):
        for args in ((0.5, 10), (0, 10.5), (True, 10), (0, False)):
            with self.assertRaises(ValueError):
                s.prepare([], *args)
            with self.assertRaises(ValueError):
                s.bin_edges(*args, 2)
        for bad_n in (2.5, True, False, -1):
            with self.assertRaises(ValueError):
                s.bin_edges(0, 10, bad_n)

    def test_prepare_conflicts_compare_full_record(self):
        rows = [rec("a", 1, True), rec("a", 1, False), rec("b", 2, True)]
        frame, counts = s.prepare(rows, 0, 10)
        self.assertEqual([r["id"] for r in frame], ["b"])
        self.assertEqual(counts["conflicting_ids"], 1)
        self.assertEqual(counts["conflicting_rows"], 2)

    def test_allocate_and_opening_reject_non_integer_or_negative(self):
        for bad_k in (1.5, -1, True, False, "2"):
            with self.assertRaises(ValueError):
                s.allocate([2, 2], bad_k, 0)
            with self.assertRaises(ValueError):
                s.opening_sample(self.frame, bad_k)
        for bad_sizes in ([0.5, 0], [0, 1.5], [-5, 2], [True, 2], [2, "1"]):
            with self.assertRaises(ValueError):
                s.allocate(bad_sizes, 1, 0)

    def test_split_bins_validates_edges_order_and_range(self):
        for bad_edges in ([], [5], [10, 5], [0, 5, 5, 10], [0.0, 5.0, 10.0], [0, True, 10]):
            with self.assertRaises(ValueError):
                s.split_bins([], bad_edges)
        with self.assertRaises(ValueError):
            s.split_bins([rec("b", 8), rec("a", 2)], self.edges)
        for bad_ts in (-1, 10, 11):
            with self.assertRaises(ValueError):
                s.split_bins([rec("x", bad_ts)], self.edges)
        for bad_row in ("not-a-dict", rec("", 1), rec("x", 1.5), rec("x", True)):
            with self.assertRaises(ValueError):
                s.split_bins([bad_row], self.edges)

    def test_coverage_and_weighted_share_enforce_membership(self):
        external = [rec("ext", 20, True)]
        duplicate = [self.frame[0], self.frame[0]]
        mismatched_ts = [rec("a", 2, True)]
        dup_frame = [rec("a", 1, True), rec("a", 2, False)]

        for bad_chosen in (external, duplicate, mismatched_ts):
            with self.assertRaises(ValueError):
                s.coverage(self.frame, bad_chosen, self.edges, 1)
            with self.assertRaises(ValueError):
                s.weighted_share(self.frame, bad_chosen, self.edges, "marker")

        with self.assertRaises(ValueError):
            s.coverage(dup_frame, [dup_frame[0]], self.edges, 1)
        with self.assertRaises(ValueError):
            s.weighted_share(dup_frame, [dup_frame[0]], self.edges, "marker")

        for bad_sparse in (-1, 1.5, True, False):
            with self.assertRaises(ValueError):
                s.coverage(self.frame, self.frame[:1], self.edges, bad_sparse)


class Report(unittest.TestCase):
    def test_known_answer_and_contrast(self):
        d = report.scenario(report.DRIFT)
        marked = sum((n * p + 50) // 100 for n, p in zip(report.VOLUME, report.DRIFT))
        self.assertAlmostEqual(d["truth"], marked / sum(report.VOLUME))
        self.assertEqual(d["counts"]["frame"], sum(report.VOLUME))
        # 150 records at 60% then the first 50 of the next bin
        self.assertGreater(d["opening"]["estimate"] - d["truth"], 0.2)
        self.assertLess(abs(d["sweep"]["mean"] - d["truth"]), 0.01)
        self.assertLess(max(d["sweep"]["max"] - d["truth"], d["truth"] - d["sweep"]["min"]), 0.15)
        flat = report.scenario(report.FLAT)
        self.assertLess(abs(flat["opening"]["estimate"] - flat["truth"]), 0.02)

    def test_committed_page_is_current_and_offline(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, "-B", os.path.join(HERE, "report.py"), "--out", out],
                           check=True, capture_output=True)
            with open(os.path.join(out, "report.html"), "rb") as f:
                built = f.read()
        with open(os.path.join(HERE, "report.html"), "rb") as f:
            self.assertEqual(f.read(), built)
        for needle in (b"http", b"<script", b"<link", b"src="):
            self.assertNotIn(needle, built)


if __name__ == "__main__":
    unittest.main()
