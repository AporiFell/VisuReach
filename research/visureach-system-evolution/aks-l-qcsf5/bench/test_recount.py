"""Independent guards against accidentally crediting invalid optimizations."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from recount import audit, summarize


HERE = Path(__file__).resolve().parent


class Matrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = {p.stem: json.loads(p.read_text()) for p in (HERE/"raw").glob("*.json")}

    def test_replay(self):
        actual = summarize(self.raw.values())
        self.assertEqual(actual, json.loads((HERE/"summary.json").read_text()))

    def test_not_deriving_from_timing(self):
        data = deepcopy(self.raw["full"])
        data["rows"][0]["output_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            audit(data)

    def test_reference_failure(self):
        data = deepcopy(self.raw["mcp"])
        data["rows"][0]["facts"][0]["sha256_rgb"] = "0"*64
        with self.assertRaises(ValueError):
            audit(data)

    def test_budget(self):
        data = deepcopy(self.raw["core"])
        data["rows"][0]["budget"]["limits"]["calls"] = 0
        with self.assertRaises(ValueError):
            audit(data)

    def test_unmatched_pair(self):
        data = deepcopy(self.raw["scale"])
        data["rows"].pop(1)
        with self.assertRaises(ValueError):
            audit(data)

    def test_missing_address(self):
        data = deepcopy(self.raw["core"])
        data["rows"][0]["proposed"][0].pop()
        with self.assertRaises(ValueError):
            audit(data)

    def test_text_cache_mismatch_preserved(self):
        failure = json.loads((HERE/"text-drift.json").read_text())
        self.assertEqual(failure["status"], "REJECT_EXACT")
        self.assertTrue(failure["same_addresses_and_ranks"])
        self.assertIn("/1/field_sha256", [x["path"] for x in failure["changes"]])
        self.assertGreater(max(abs(x["off"]-x["on"]) for x in failure["changes"]
                               if x["path"].endswith("/cosine")), 0)


if __name__ == "__main__":
    unittest.main()
