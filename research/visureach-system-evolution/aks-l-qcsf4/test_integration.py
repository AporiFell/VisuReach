"""Small integration-level controls; fixture receipts are not original evidence."""
import unittest

from engine import Budget, orchestrate


TASK = dict(task_id="rev-1", source="fixture-sha", scope="grant0:stream0:clock0",
            question="Do the observations distinguish the two mechanisms?")
BASE = {k: TASK[k] for k in ("task_id", "source", "scope")}


def call(algorithm, query):
    return dict(algorithm=algorithm, query=query, gap=query, expect="eligible address", limit=1)


def proposal(id_, ordinal, pts, **other):
    return dict(status="UNKNOWN", candidates=[dict(id=id_, ordinal=ordinal, pts=pts, selected=True)], **other)


class ChainControls(unittest.TestCase):
    def test_veto_is_local_and_one_receipt_preserves_ambiguity(self):
        def x(_):
            return proposal("w1", 7, 2800, excluded=["w1"], local_reason="X sees redundancy")

        def y(req):
            if req["query"] == "witness-1":
                return proposal("w1", 7, 2800)
            return dict(status="NOT_SAMPLED", candidates=[])

        def deliver(req, candidate):
            return [dict(BASE, call_id=req["call_id"], id=candidate["id"],
                         pts=candidate["pts"], ordinal=candidate["ordinal"],
                         reference="test-fixture::only-one-witness")]

        def decision(view):
            log = view["history"]
            if not log:
                return {"calls":[call("X","witness-1"), call("Y","witness-1")], "parallel":True}
            self.assertEqual(log[0]["eligible"], [])
            self.assertEqual(log[1]["eligible"], ["w1"])
            if not log[1]["receipts"]:
                return {"inspect":[{"call_id":"c2","id":"w1"}], "gap":"Independent witness", "expect":"fixture receipt"}
            if len(log) == 2:
                return {"calls":[call("Y","witness-2")]}
            self.assertEqual(log[1]["status"], "OBSERVED")
            self.assertEqual(log[2]["status"], "NOT_SAMPLED")
            return {"stop":"UNKNOWN", "reason":"Both mechanisms remain possible with only one witness"}

        report = orchestrate(TASK, {"X":x,"Y":y}, decision, verify=deliver,
                             authorize=lambda req: all(req.get(k)==v for k,v in BASE.items()),
                             parallel_safe={"X","Y"},
                             budget=Budget(max_calls=3,max_candidates=3,max_picks=1))
        self.assertEqual(report["status"], "UNKNOWN")
        self.assertEqual(report["metrics"]["inspections"], 1)
        self.assertEqual(report["decisions"][0]["execution"],"parallel")
        self.assertEqual(report["evidence"], [])

    def test_deny_prior_to_provider(self):
        def provider(_):
            self.fail("Unauthorized source descriptor reached decision provider")
        report = orchestrate(TASK, {"Y":lambda _: None}, provider, authorize=lambda _: False)
        self.assertEqual((report["status"], report["reason"], report["view"]), ("BLOCKED", "host_denied", None))

    def test_provider_missing_does_not_run_placeholder(self):
        def algorithm(_):
            self.fail("Algorithm ran without a decision provider")
        report = orchestrate(TASK, {"Y":algorithm}, None, authorize=lambda _: True)
        self.assertEqual((report["status"],report["reason"]),("BLOCKED","no_provider"))
        self.assertEqual(report["metrics"]["calls"],0)
