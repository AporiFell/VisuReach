"""Mechanism controls only. These callbacks are not a model, verifier or video benchmark."""
import io
import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier, Event

from engine import Binding, Budget, Intermediates, JsonLinesProvider, orchestrate


TASK = dict(task_id="t", source="sha", scope="clock:0:grant1", question="Before or after?",
            hypotheses=["before", "after", "indeterminate"])
BINDING = Binding("t", "sha", TASK["scope"], "g1", 0, "1/90000@clock", "d", "p", "m")
REF = {"call_id": "c1", "id": "5"}
REF2 = {"call_id": "c2", "id": "5"}
OBS = dict(stop="OBSERVED", reason="One independent view.", evidence=[REF])
STOP = dict(stop="UNKNOWN", reason="No verified comparison.")


def call(name="x", query="appearance", **kwargs):
    return dict(algorithm=name, query=query, gap="missing " + query, limit=1,
                expect="candidate address", **kwargs)


def inspect(*refs):
    return dict(inspect=list(refs), gap="proposal only", expect="original verification")


def proposal(req):
    return dict(status="OBSERVED", candidates=[dict(id="5", selected=True, ordinal=5,
                                                   pts=7, measurement=None, score=0)])


def verify(req, c):
    return [{k: req[k] for k in ("task_id", "source", "scope", "call_id")} |
            dict(id=c["id"], reference="independent:5", ordinal=5, pts=7)]


def play(*actions, **kwargs):
    it = iter(actions)
    algorithms = kwargs.pop("algorithms", {"x": proposal, "y": proposal})
    provider = kwargs.pop("provider", lambda view: next(it))
    authorize = kwargs.pop("authorize", lambda req: True)
    return orchestrate(TASK, algorithms, provider, authorize=authorize, mode="control", **kwargs)


class Scheduler(unittest.TestCase):
    def test_no_agent_no_fabrication(self):
        r = play(provider=None)
        self.assertEqual((r["status"], r["reason"], r["metrics"]["calls"]),
                         ("BLOCKED", "no_provider", 0))

    def test_preflight_before_question_or_source(self):
        calls = []
        for auth in [None, lambda req: False, lambda req: 1, lambda req: 1/0]:
            r = play(provider=calls.append, authorize=auth)
            self.assertEqual((r["status"], r["view"]), ("BLOCKED", None))
        self.assertFalse(calls)

    def test_authorization_and_scope(self):
        invoked = []
        r = play(dict(calls=[call(), call("y")]), algorithms={"x": invoked.append, "y": proposal},
                 authorize=lambda req: req.get("algorithm") != "y")
        self.assertEqual(r["status"], "BLOCKED")
        self.assertFalse(invoked)
        for c in [call(scope="larger"), call(source="other"), call(task_id="new")]:
            r = play(dict(calls=[c]))
            self.assertEqual((r["reason"], r["metrics"]["calls"]), ("invalid_decision", 0))

    def test_no_receipt_no_observed_even_if_raw_says_so(self):
        seen = []
        r = play(dict(calls=[call()]), OBS, verify=lambda *args: seen.append(args))
        self.assertFalse(seen)
        self.assertEqual(r["reason"], "unverified_stop")
        row = r["view"]["history"][0]
        self.assertEqual((row["status"], row["eligible"], row["result"]["status"]),
                         ("UNKNOWN", ["5"], "OBSERVED"))

    def test_explicit_inspection_preserves_competitors(self):
        r = play(dict(calls=[call()]), inspect(REF), OBS, verify=verify)
        self.assertEqual(r["status"], "OBSERVED")
        self.assertEqual(r["view"]["task"]["hypotheses"], TASK["hypotheses"])
        self.assertEqual(r["view"]["history"][0]["receipts"], verify(
            r["view"]["history"][0]["request"], {"id": "5"}))
        self.assertEqual((r["metrics"]["inspections"], r["evidence"]), (1, [REF]))
        self.assertEqual(r["decisions"][0]["change"][0]["status"], "UNKNOWN")

    def test_verifier_rejects_bad_reference_or_foreign_binding(self):
        for key, value in [("task_id", "u"), ("source", "rev"), ("scope", "grant2"),
                           ("call_id", "c2"), ("id", "6"), ("ordinal", 6), ("pts", 7.0),
                           ("reference", ""), ("query", "foreign")]:
            def invalid(req, cand):
                return [verify(req, cand)[0] | {key: value}]
            r = play(dict(calls=[call()]), inspect(REF), OBS, verify=invalid)
            self.assertEqual((r["status"], r["evidence"]), ("UNKNOWN", []))

    def test_revoke_during_inspect_or_after(self):
        for during in ("inspect", "stop"):
            live = [True]
            def check(req, candidate):
                if during == "inspect":
                    live[0] = False
                return verify(req, candidate)
            def provider(view):
                if not view["history"]:
                    return dict(calls=[call()])
                if not view["history"][0]["receipts"]:
                    return inspect(REF)
                live[0] = False
                return OBS
            r = play(authorize=lambda req: live[0], verify=check, provider=provider)
            self.assertEqual((r["status"], r["view"], r["evidence"], r["decisions"]),
                             ("BLOCKED", None, [], []))

    def test_inspection_cap_independent_of_call_cap(self):
        seen = []
        def missing(req, c):
            seen.append(c)
            return []
        pair = dict(calls=[call(), call("y")])
        r = play(pair, inspect(REF), inspect(REF2), verify=missing, budget=Budget(max_picks=1))
        self.assertEqual((len(seen), r["reason"]), (1, "inspection_budget_refused"))
        r = play(pair, inspect(REF, REF2), verify=missing, budget=Budget(max_picks=1))
        self.assertEqual(r["metrics"]["inspections"], 0)
        self.assertEqual(play(pair, inspect(REF))["reason"], "no_verifier")
        self.assertEqual(play(pair, STOP | dict(picks=[REF, REF2]),
                              budget=Budget(max_picks=1))["reason"], "invalid_decision")

    def test_local_exclusion_cannot_delete_peer(self):
        def veto(req):
            return proposal(req) | dict(excluded=["5"], local_reason="similar",
                                        global_remove=["5"])
        r = play(dict(calls=[call(), call("y")]), inspect(REF2), OBS | dict(evidence=[REF2]),
                 algorithms={"x": veto, "y": proposal}, verify=verify)
        x, y = r["view"]["history"]
        self.assertEqual((x["eligible"], x["status"]), ([], "FOUND_NOT_SELECTED"))
        self.assertEqual(x["result"]["candidates"][0]["id"], "5")
        self.assertEqual((y["eligible"], r["evidence"]), (["5"], [REF2]))
        self.assertEqual(play(dict(calls=[call()]), inspect(REF), algorithms={"x": veto},
                              verify=verify)["reason"], "invalid_decision")

    def test_states_and_independent_new_query(self):
        for kind in ("NOT_SAMPLED", "NOT_FOUND", "NOT_APPLICABLE", "UNKNOWN",
                     "FOUND_NOT_SELECTED"):
            def missing(req):
                return dict(status=kind, candidates=[])
            def policy(view):
                hits = view["history"]
                if not hits:
                    return dict(calls=[call()])
                if len(hits) == 1 and hits[0]["status"] == kind:
                    return dict(calls=[call("y", "motion")])
                return STOP
            r = play(provider=policy, algorithms={"x": missing, "y": proposal})
            self.assertEqual(r["status"], "UNKNOWN")
            self.assertEqual(r["view"]["history"][1]["request"]["query"], "motion")
            self.assertEqual(r["view"]["task"]["hypotheses"], TASK["hypotheses"])

    def test_budgets_checked_before_any_batch_member(self):
        for b in [Budget(max_calls=1), Budget(max_candidates=1),
                  Budget(max_work=3), Budget(max_memory=1)]:
            r = play(dict(calls=[call(), call("y")]), budget=b,
                     costs={k: dict(memory=2, work=2) for k in ("x", "y")})
            self.assertEqual((r["reason"], r["metrics"]["calls"]), ("budget_refused", 0))
        self.assertRaises(ValueError, Budget, max_calls=True)

    def test_admitted_parallel_rendezvous_and_serial_fallback(self):
        barrier = Barrier(2, timeout=3)
        def worker(req):
            barrier.wait()
            return proposal(req)
        pair = dict(calls=[call(), call("y")], parallel=True)
        r = play(pair, STOP, algorithms={"x": worker, "y": worker}, parallel_safe=["x", "y"])
        self.assertEqual(r["decisions"][0]["execution"], "parallel")
        self.assertEqual([row["request"]["algorithm"] for row in r["view"]["history"]], ["x","y"])
        self.assertTrue(all(row["error"] is None for row in r["view"]["history"]))
        for safe, cap in [([], 10), (["x", "y"], 3)]:
            r = play(pair, STOP, parallel_safe=safe, budget=Budget(max_memory=cap),
                     costs={"x": {"memory": 2}, "y": {"memory": 2}})
            self.assertEqual(r["decisions"][0]["execution"], "serial")

    def test_result_integrity_and_failed_peer(self):
        for x in [lambda req: 1/0, lambda req: proposal(req) | {"source": "other"},
                  lambda req: proposal(req) | {"binding": {"source": "other"}},
                  lambda req: proposal(req) | {"huge": "X" * 1024},
                  lambda req: proposal(req) | {"n": float("nan")}]:
            r = play(dict(calls=[call(), call("y")]), STOP, algorithms={"x": x, "y": proposal},
                     budget=Budget(max_raw_bytes=512))
            m, n = r["view"]["history"]
            self.assertEqual((m["status"], m["eligible"], n["eligible"]), ("UNKNOWN", [], ["5"]))
            self.assertTrue(m["error"])

    def test_callbacks_cannot_mutate_ledger(self):
        def policy(v):
            if not v["history"]:
                return dict(calls=[call()])
            v["history"][0]["result"]["candidates"].clear()
            v["history"][0]["receipts"] = [{"id":"5","call_id":"c1"}]
            v["task"]["hypotheses"].clear()
            return OBS
        r = play(provider=policy)
        self.assertEqual(r["reason"], "unverified_stop")
        c = r["view"]["history"][0]["result"]["candidates"][0]
        self.assertEqual((c["measurement"], c["score"]), (None, 0))
        self.assertEqual(len(r["view"]["task"]["hypotheses"]), 3)

    def test_json_lines_roundtrip_and_invalid_input(self):
        w = io.StringIO()
        reader = io.StringIO(json.dumps(dict(calls=[call()])) + "\n" + json.dumps(STOP) + "\n")
        r = play(provider=JsonLinesProvider(reader, w))
        self.assertEqual(r["reason"], STOP["reason"])
        a, b = [json.loads(line) for line in w.getvalue().splitlines()]
        self.assertEqual(a["history"], [])
        self.assertEqual(b["history"][0]["eligible"], ["5"])
        for bad in ["", '{"stop":"UNKNOWN","stop":"OBSERVED"}', 'null!']:
            r = play(provider=JsonLinesProvider(io.StringIO(bad), io.StringIO()))
            self.assertEqual(r["status"], "BLOCKED")


class Sharing(unittest.TestCase):
    def test_task_private_singleflight_and_failed_build(self):
        cache = Intermediates(BINDING, lambda *key: True, 5)
        def request():
            return cache.get(BINDING, "rgb", (5, 0), build)
        gate = Event()
        def build():
            if not gate.wait(3):
                raise TimeoutError()
            return b"rgb"
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(request), pool.submit(request)
            deadline = time.monotonic() + 2
            while not cache.stats()["waits"] and time.monotonic() < deadline:
                time.sleep(.001)
            gate.set()
            self.assertEqual(a.result(), b.result())
        self.assertEqual(cache.stats()["waits"], 1)
        request()
        self.assertEqual(cache.stats()["hits"], 1)
        self.assertEqual(cache.stats()["builds"], 1)
        self.assertRaises(ZeroDivisionError, cache.get, BINDING, "clock", None, lambda: 1/0)
        cache.get(BINDING, "clock", None, lambda: b"clk")
        self.assertEqual((cache.stats()["evictions"], cache.stats()["bytes"]), (1, 3))
        cache.get(BINDING, "rgb", (5, 0), lambda: b"larger")
        self.assertEqual(cache.stats()["bytes"], 3)
        cache.close()
        self.assertEqual(cache.stats()["bytes"], 0)
        self.assertRaises(PermissionError, request)

    def test_only_exact_immutable_intermediates(self):
        cache = Intermediates(BINDING, lambda *key: True, 4)
        for key in vars(BINDING):
            altered = replace(BINDING, **{key: 1 if key == "stream" else "changed"})
            self.assertRaises(ValueError, cache.get, altered, "visual", (5, 7), lambda: b"v")
        for kind, addr in [("ticket", None), ("result", None), ("clock",(1,2)),
                           ("rgb", (1, 2.0)), ("visual", (False, 7))]:
            self.assertRaises(ValueError, cache.get, BINDING, kind, addr, lambda: b"x")
        self.assertRaises(ValueError, cache.get, BINDING, "clock", None, lambda: bytearray(b"x"))
        for i in [0, 1, 0]:
            cache.get(BINDING, "rgb", (0, i), lambda: b"v")
        self.assertEqual(cache.stats()["builds"], 3)

    def test_closed_generation_not_resurrected(self):
        for changed_on_hit in [True, False]:
            live = [True]
            cache = Intermediates(BINDING, lambda *key: live[0], 8)
            def revoke():
                live[0] = False
                return b"old"
            if changed_on_hit:
                cache.get(BINDING, "clock", None, lambda: b"old")
                live[0] = False
            self.assertRaises(PermissionError, cache.get, BINDING, "clock", None, revoke)
            live[0] = True
            self.assertRaises(PermissionError, cache.get, BINDING, "clock", None, lambda: b"x")
            self.assertEqual(cache.stats()["bytes"], 0)


if __name__ == "__main__":
    unittest.main()
