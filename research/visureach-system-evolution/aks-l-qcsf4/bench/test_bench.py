"""Research receipt and score controls (offline, no AKS checkout or MCP needed)."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as e
import score


class TestBench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = score.load(e.HERE/"raw", "rows.json")
        cls.plan = e.read_plan(e.HERE/"native.json")

    def test_projected_board(self):
        self.assertEqual(len(e.public_board()), 24)
        for code in e.TASKS:
            data, p = e.project(code)
            for d in [data, p]:
                self.assertFalse(set(d) & {"labels", "cost"})
            self.assertIn(p["target"], p["available"])

    def test_ordered_skip_not_weighted_vote(self):
        self.assertEqual(e.allocate([[1, 2, 9], [1, 3, 8], [3, 1, 4]]), [1, 3, 4, 2])
        self.assertEqual(e.allocate([[], [0, 1], [1]]), [0, 1])
        self.assertEqual(e.allocate([[], []]), [])

    def test_half_open_and_sparse(self):
        labels = [["role", 10, 11, 100, 100]]
        self.assertEqual(score.hits(labels, [9, 11]), set())
        self.assertEqual(score.hits(labels, [10, 10]), {"role:10-11"})
        self.assertEqual(score.hits([], [10]), set())

    def test_no_foreign_dimension(self):
        _, p = e.project("T13")
        with self.assertRaises(ValueError):
            e.expand([False, [["events", "missing", "possible", "cockpit"]]], p)

    def test_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/"x.json"
            f.write_text('{"T01": [], "T01": []}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                e.read_plan(f)

    def test_no_hard_exclusion_or_mutated_pts(self):
        r, p = e.project("T22")
        for modification in ("pts", "request", "rejection", "peer"):
            edited = copy.deepcopy(self.rows["T22/C*"])
            if modification == "pts":
                edited["pts"][0] += 1
            elif modification == "request":
                edited["source"] = "0"*64
            elif modification == "rejection":
                edited["proposed_rejections"] = ["icewall"]
            else:
                edited["calls"][0]["eligible"].pop()
            with self.assertRaises(ValueError):
                score.audit_row(edited, "T22", "C*", p, r, self.plan["T22"])

    def test_omitting_a_negative_control_fails(self):
        data = score.load(e.HERE/"raw", "mcp.json")
        data["D"]["audit"]["rejected"].pop()
        with self.assertRaises(ValueError):
            score.proof(self.rows, data)

    def test_distinct_addresses_not_multiple_witnesses(self):
        data = score.load(e.HERE/"raw", "mcp.json")
        self.assertEqual(score.proof(self.rows, data)["unique_addresses"], 12)
        data["D+"]["audit"]["verified"][0]["rgb_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            score.proof(self.rows, data)


if __name__ == "__main__":
    unittest.main()
