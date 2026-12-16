"""Offline receipt checks, no model download. Run summarize for live-output checks."""
from pathlib import Path
import json
import unittest


HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE / name).read_bytes())


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load("results.json")

    def test_q5_control(self):
        packed, aligned = load("packed.json"), load("aligned.json")
        self.assertEqual(packed["sha256"], self.d["photo"]["source"])
        self.assertEqual(packed["sha256"], aligned["sha256"])
        self.assertEqual(sum(row["query_pairs"] for row in packed["pairs"]), 98)
        self.assertFalse(packed["pairs"][1]["same_order"])
        self.assertGreater(packed["pairs"][1]["absolute_max_cosine_delta"], 0)
        for row in aligned["pairs"]:
            self.assertTrue(row["same_order"])
            self.assertEqual(row["absolute_max_cosine_delta"], 0)

    def test_exact_outputs_and_fields(self):
        self.assertEqual(set(self.d), {"photo", "short", "text", "evict"})
        for task in self.d.values():
            cold, strict = (task["arms"][name] for name in ("cold", "strict"))
            self.assertEqual(len(cold["rounds"]), len(task["supports"]))
            for a, b in zip(strict["rounds"], cold["rounds"], strict=True):
                self.assertTrue(a["exact"])
                self.assertEqual(a["field"], b["field"])
                self.assertEqual(a["output"], b["output"])
                self.assertFalse(a["queue_changed"])
                self.assertEqual((a["changed"], a["max_delta"]), (0, 0))
            for arm in (cold, strict):
                self.assertEqual(len(arm["runs"]), 2)
                for receipt in arm["runs"]:
                    self.assertEqual(receipt["output"], cold["runs"][0]["output"])

    def test_accounting(self):
        for task in self.d.values():
            for arm in task["arms"].values():
                for run in arm["runs"]:
                    s = run["stats"]
                    self.assertEqual(s["field_pairs"], sum(r["scores"] for r in arm["rounds"]))
                    self.assertEqual(s["image_encodings"] + s["feature_hits"],
                                     sum(map(len, task["supports"])))
                    self.assertEqual(s["image_encodings"], sum(r["vision"] for r in arm["rounds"]))
                    self.assertEqual(s["text_encodings"], sum(r["text"] for r in arm["rounds"]))
                    self.assertEqual(s["model_loads"], 1)
                    self.assertEqual(s["hash_checks"], 2 * len(task["supports"]))
                    self.assertLessEqual(s["feature_bytes"], task["feature_bytes"])

    def test_real_tie(self):
        arms = self.d["photo"]["arms"]
        a, b = (arms[name]["rounds"][1] for name in ("cold", "stock"))
        self.assertTrue(b["queue_changed"])
        self.assertEqual(sorted(a["coffee"])[0][1], sorted(a["coffee"])[1][1])
        self.assertEqual(sorted(a["coffee"])[0][2], 1)
        self.assertEqual(sorted(b["coffee"])[0][2], 2)

    def test_text_only(self):
        arms = self.d["text"]["arms"]
        for key in ("stock", "strict"):
            self.assertEqual(sum(r["vision"] for r in arms[key]["rounds"][1:]), 0)
        self.assertGreater(arms["stock"]["rounds"][1]["changed"], 0)
        self.assertEqual(arms["stock"]["rounds"][1]["text"], 1)
        self.assertEqual(arms["strict"]["rounds"][1]["text"], 2)

    def test_lru_interference(self):
        task = self.d["evict"]
        self.assertEqual(task["feature_bytes"], 11 * 2048 + 512)
        strict = task["arms"]["strict"]
        self.assertEqual([r["vision"] for r in strict["rounds"]], [8, 8, 8, 0])
        self.assertGreaterEqual(strict["runs"][0]["stats"]["feature_evictions"], 5)


if __name__ == "__main__":
    unittest.main()
