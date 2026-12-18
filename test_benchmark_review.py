"""Synthetic-only end-to-end checks for the offline reviewer."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from benchmark_review import RATE, load, np, review, sf


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        dry = np.random.default_rng(19).normal(0, .12, RATE)
        reference = np.tanh(dry + .6 * np.roll(dry, 1))
        for name, audio in {"dry": dry, "reference": reference, "capture": reference / 2}.items():
            sf.write(self.root / (name + ".wav"), audio, RATE, subtype="FLOAT")
        self.data = {
            "dry": "dry.wav",
            "takes": [
                {"id": "a", "split": "val", "start": 0, "length": 12000},
                {"id": "b", "split": "test", "start": 18000, "length": 12000},
            ],
            "tones": {"example": {"reference": "reference.wav", "capture": "capture.wav"}},
        }
        self.manifest = self.root / "manifest.json"
        self.out = self.root / "review"

    def run_review(self):
        self.manifest.write_text(json.dumps(self.data), encoding="utf-8")
        review(self.manifest, self.out)

    def test_scores_and_level_matched_pair(self):
        self.run_review()
        with (self.out / "scores.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[-1]["worst_test_take"], "b")
        self.assertAlmostEqual(float(rows[-1]["esr"]), .25)
        self.assertAlmostEqual(float(rows[-1]["level_db"]), -6.0206, places=4)
        pair = load(self.out / rows[1]["ab_file"])
        np.testing.assert_allclose(pair[:12000], pair[-12000:], atol=2e-7)
        self.assertFalse(pair[12000:-12000].any())
        with self.assertRaises(FileExistsError):
            self.run_review()

    def test_rejects_overlap_and_dry_bypass(self):
        self.data["takes"][1]["start"] = 1000
        with self.assertRaisesRegex(ValueError, "must not overlap"):
            self.run_review()
        self.data["takes"][1]["start"] = 18000
        self.data["tones"]["example"]["capture"] = "dry.wav"
        with self.assertRaisesRegex(ValueError, "check bypass"):
            self.run_review()
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
