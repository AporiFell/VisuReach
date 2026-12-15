import json
from dataclasses import replace
from pathlib import Path
import unittest

from controls import run, fixture
from scope import (Vote, admit, HostScope, digest, propose, pool_for, select, authorize_record,
                   counterfactual)
from study import build

ROOT = Path(__file__).resolve().parent


def raw(case="apollo124"):
    return json.loads((ROOT/"raw"/(case+".json")).read_text())


class Tests(unittest.TestCase):
    def test_self_veto_and_late_joint(self):
        r = run()
        self.assertEqual(r["a_raw"], [5, 1, 10])
        self.assertEqual(r["b_raw"], [8, 5, 4])
        self.assertEqual(r["simple"], [5, 8, 1])
        self.assertEqual(r["scoped"], [1, 8, 10])
        self.assertEqual(r["address_5"], {"appearance": "local_exclusion", "motion": "nominated"})
        self.assertIn(5, r["b_raw"])
        self.assertNotIn(5, r["global_A"])
        self.assertIn(6, r["new_dimension"])
        self.assertNotIn(6, r["a_raw"] + r["b_raw"])
        self.assertEqual(r["before_unchanged"], r["scoped"])
        self.assertEqual(set(r["still_available"].values()), {"no_nomination"})

    def test_address_survives_via_peer(self):
        p = fixture()
        v = Vote(p.binding, "appearance", (6, 1, 2), frozenset({6}), "low", b"raw")
        w = Vote(p.binding, "motion", (6, 9, 3), frozenset(), "none", b"raw")
        q = p.add(v).add(w)
        self.assertIn(6, select(q, "local"))
        self.assertNotIn(6, counterfactual(q, v.role))
        self.assertEqual(select(q, "local"), [1, 6, 2])
        self.assertTrue(q.inspect(6)["point"].low)

    def test_host_only_hard_gate(self):
        p = fixture()
        b = p.binding
        narrow = admit(b, p.support, HostScope(b, (100, 1100), ((3, 300, digest("verified")),)))
        self.assertEqual(set(dict(narrow.hard)), {0, 3, 11})
        v = Vote(b, "X", (3,), frozenset(), "source_invalid", b"raw")
        self.assertRaises(ValueError, narrow.add, v)
        self.assertRaises(ValueError, admit, b, p.support, v)
        self.assertRaises(ValueError, admit, b, p.support, HostScope(b, (0, 1300)))
        self.assertRaises(ValueError, admit, b, p.support, HostScope(b, b.span, ((3, 301, digest("x")),)))
        self.assertRaises(ValueError, admit, b, p.support, HostScope(b, b.span, ((3, 300, "low"),)))
        self.assertFalse(p.add(v).hard)

    def test_unknown_or_empty(self):
        p = fixture()
        self.assertEqual(p.inspect(99), {"state": "unknown"})
        self.assertEqual(select(p), [])
        self.assertEqual(p.inspect(1)["by_role"], {})
        self.assertRaises(ValueError, select, p, "unsafe_A")

    def test_invalid_vote(self):
        p = fixture()
        v = Vote(p.binding, "X", (1,), frozenset(), "none", b"raw")
        for order in [(1, 1), (15,), (True,), (0, 1, 2, 3), [1]]:
            self.assertRaises(ValueError, p.add, replace(v, order=order))
        self.assertRaises(ValueError, p.add(v).add, v)
        self.assertRaises(ValueError, p.add, replace(v, binding=replace(p.binding, stream=1)))
        self.assertRaises(ValueError, p.add, replace(v, binding=replace(p.binding, query="new")))
        self.assertRaises(ValueError, p.add, replace(v, binding=replace(p.binding, k=4)))

    def test_bound_receipt(self):
        r = raw()
        for col, val in (("stream", 1), ("time_base", [1, 1]), ("source", "wrong")):
            self.assertRaises(ValueError, authorize_record, dict(r, result={**r["result"], col: val}), "wide", 3)
        self.assertRaises(ValueError, authorize_record, r, "wide", 5)
        r["fusion"]["3"]["wide"][0]["pts"] += 1
        self.assertRaises(ValueError, pool_for, r, "wide", 3)

    def test_exclusion_and_budget_are_different(self):
        p = pool_for(raw(), "wide", 3)
        self.assertEqual(p.inspect(3427)["by_role"], {"A":"nominated", "B":"local_exclusion"})
        self.assertIn(3427, select(p, "local"))
        self.assertNotIn(3427, counterfactual(p, "B"))
        self.assertNotIn(3427, select(p, "marginal"))
        self.assertIn(3427, select(p, "A"))
        self.assertIsInstance(p.votes[0].original, bytes)

    def test_original_no_mutation(self):
        data = raw("greenland_nasa")
        original = digest(data)
        for k in (3, 4):
            for q in data["request"]["queries"]:
                p = pool_for(data, q["id"], k)
                v = p.add(propose(p, data, "C"))
                for mode in ("local", "union", "protect", "marginal", "soft"):
                    self.assertEqual(len(set(select(v, mode))), k)
                self.assertEqual(select(v, "B"), select(p, "B"))
        self.assertEqual(digest(data), original)

    def test_all_q2_arms_and_counts(self):
        old = json.loads((ROOT.parent/"aks-l-qcsf2/events/results.json").read_text())["cases"]
        for key, ref in old.items():
            name, k = key.split("@")
            data = raw(name)
            self.assertEqual(ref["support_sha256"], data["support_sha256"])
            self.assertEqual(ref["request_sha256"], data["result"]["request_sha256"])
            now = build(data, int(k))["pair"]["AB"]["arms"]
            for role, original in (("A", "qcsf1"), ("B", "fusion")):
                for new, before in (("picks", "picks"), ("recall", "event_recall"),
                                    ("short", "short_recall"), ("repeated", "repeated"),
                                    ("bracket", "in_bracket")):
                    self.assertEqual(now[role][new], ref["arms"][original][before])


if __name__ == "__main__":
    unittest.main()
