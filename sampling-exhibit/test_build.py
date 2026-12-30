"""python -m unittest discover -s sampling-exhibit"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class Exhibit(unittest.TestCase):
    def test_page_is_current_offline_and_shows_the_saved_results(self):
        with tempfile.TemporaryDirectory() as out:
            # build.py itself fails if the re-run disagrees with the saved report
            subprocess.run([sys.executable, "-B", os.path.join(HERE, "build.py"), "--out", out],
                           check=True, capture_output=True)
            with open(os.path.join(out, "index.html"), "rb") as f:
                built = f.read()
        with open(os.path.join(HERE, "index.html"), "rb") as f:
            self.assertEqual(f.read(), built)
        for needle in (b"2/12", b"12/12", b"35.8%", b"58.5%", b"28.2% to 45.5%",
                       b"every record below is invented", b"does not establish",
                       b"19,165", b"16,523", b"0.737", b"0.416", b"Austine Itua"):
            self.assertIn(needle, built)
        for needle in (b"http:", b"https:", b"<script", b"<link", b"src="):
            self.assertNotIn(needle, built)

    def test_model_scores_match_the_recorded_evidence(self):
        saved = subprocess.run(["git", "-C", HERE, "show", "4ee8e0a:exhibit/data.json"], capture_output=True)
        if saved.returncode:
            self.skipTest("commit 4ee8e0a is not available in this checkout")
        metrics = json.loads(saved.stdout)["metrics"]
        sys.path.insert(0, HERE)
        import build
        for name, _, f1, right in build.MODELS:
            m = metrics[name.lower()]
            self.assertEqual((round(m["macro_f1"], 3), m["correct"], m["n"]), (f1, right, build.LABELED))


if __name__ == "__main__":
    unittest.main()
