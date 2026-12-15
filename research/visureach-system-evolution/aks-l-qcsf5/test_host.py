"""Host-only regression: fake semantic nominations; actual MCP in host.py --smoke."""
import json
from pathlib import Path
import tempfile
import unittest

from host import Runtime, Limits, trace, LiveMCP, q4

G = dict(task_id="q5-host-unit",source="s",scope="grant1:clock1:stream0")
TASK = dict(G,question="What is known?")
REF = {"call_id":"c1","id":"frame-0"}
STOP = {"stop":"UNKNOWN","reason":"One source is not a semantic conclusion."}
LOOK = {"inspect":[REF],"gap":"independent read","expect":"a receipt"}
SHOW = {"disclose":{"images":[REF]}}


def permit(req):
    return all(req.get(k)==v for k,v in G.items())


def invoke(*names):
    return {"calls":[dict(algorithm=name,limit=2,gap="unknown",expect="address",query="q")
                     for name in names], "parallel":len(names)>1}


def nom(req):
    return dict(status="UNKNOWN",candidates=[dict(id="frame-0",ordinal=0,pts=0,selected=True,
                                                   note="not independently verified")])


def checked(req, row):
    return [dict(G,call_id=req["call_id"],id=row["id"],ordinal=0,pts=0,reference="private-verifier-id")]


def runtime(**kw):
    opts = dict(algorithms={"X":nom,"Y":nom},authorize=permit,verify=checked,
                image=lambda r:b"fake-png-payload")
    opts.update(kw)
    return Runtime(TASK,**opts)


class Controls(unittest.TestCase):
    def test_distinct_ledgers_after_more_calls_and_deferred_disclosure(self):
        seen=[]
        plan=trace([invoke("X"),LOOK,invoke("Y"),SHOW,{"disclose":{"details":["c1"]}},STOP])
        def provider(view):
            seen.append(view)
            return plan(view)
        out=runtime(limits=Limits(context_images=1,observations=1)).run(provider)
        self.assertEqual(out["status"],"UNKNOWN")
        self.assertEqual(len(out["addresses"]),1)
        self.assertEqual(out["addresses"][0]["verified"],[REF])
        self.assertEqual([x["algorithm"] for x in out["addresses"][0]["nominations"]],["X","Y"])
        self.assertEqual(out["budgets"]["observation"]["attempts"],1)
        self.assertEqual(out["budgets"]["context"]["images"],1)
        self.assertNotIn("private-verifier-id",json.dumps(seen))
        self.assertEqual(sum(len(q4._encode(x).encode()) for x in seen),out["budgets"]["context"]["bytes"])
        self.assertEqual(len(seen[4]["images"]),1)
        self.assertEqual(seen[5]["history"][0]["result"]["candidates"][0]["pts"],0)
        self.assertEqual(out["view"]["history"][0]["receipts"][0]["reference"],"private-verifier-id")

    def test_rejected_observation_does_not_erase_first_receipt(self):
        look2=dict(LOOK,inspect=[dict(REF,call_id="c2")])
        out=runtime(limits=Limits(observations=1)).run(trace([invoke("X"),LOOK,invoke("Y"),look2,STOP]))
        self.assertEqual(out["reason"],"inspection_budget_refused")
        self.assertEqual(out["addresses"][0]["verified"],[REF])
        self.assertEqual(len(out["addresses"][0]["nominations"]),2)

    def test_failed_inspection_still_charged(self):
        out=runtime(verify=lambda *a:[]).run(trace([invoke("X"),LOOK,STOP]))
        self.assertEqual(out["budgets"]["observation"]["attempts"],1)
        self.assertEqual(out["addresses"][0]["verified"],[])

    def test_local_exclusion_unchanged_peer_and_tied_location(self):
        def veto(req):
            return dict(nom(req),excluded=["frame-0"],local_reason="redundancy")
        out=runtime(algorithms={"X":veto,"Y":nom},parallel_safe={"X","Y"}).run(
            trace([invoke("X","Y"),dict(LOOK,inspect=[dict(REF,call_id="c2")]),STOP]))
        self.assertEqual([x["eligible"] for x in out["addresses"][0]["nominations"]],[False,True])
        self.assertEqual(out["addresses"][0]["verified"][0]["call_id"],"c2")
        self.assertEqual(out["decisions"][0]["execution"],"parallel")

    def test_revoke_during_context_request_denies_historical_access(self):
        active=True
        calls=[]
        def provider(view):
            nonlocal active
            calls.append(view)
            if not view["history"]:
                return invoke("X")
            active=False
            return {"disclose":{"details":["c1"]}}
        out=runtime(authorize=lambda req:active and permit(req)).run(provider)
        self.assertEqual(len(calls),2)
        self.assertEqual((out["status"],out["view"],out["addresses"],out["disclosures"]),
                         ("BLOCKED",None,[],[]))

    def test_zero_context_hides_everything(self):
        calls=[]
        out=runtime(limits=Limits(context_bytes=0)).run(calls.append)
        self.assertEqual((calls,out["status"],out["metrics"]["calls"]),([],"UNKNOWN",0))

    def test_context_exhaustion_preserves_evidence(self):
        out=runtime(limits=Limits(context_images=0)).run(trace([invoke("X"),LOOK,SHOW,STOP]))
        self.assertEqual(out["reason"],"context_budget_or_reference_refused")
        self.assertEqual((out["budgets"]["context"]["images"],out["addresses"][0]["verified"]),(0,[REF]))

    def test_candidate_only_cannot_unlock_image(self):
        calls=[]
        out=runtime(limits=Limits(context_images=1),image=calls.append).run(trace([invoke("X"),SHOW,STOP]))
        self.assertEqual((calls,out["budgets"]["context"]["images"]),([],0))

    def test_whole_discovery_wave_reserved_before_cost(self):
        ran=[]
        f=lambda req:ran.append(req) or nom(req)
        opts=dict(algorithms={"X":f,"Y":f}, costs={"X":dict(samples=2,features=4),
                    "Y":lambda req: dict(samples=2,features=2)})
        for cfg in [Limits(samples=3),Limits(features=5),Limits(candidates=3),Limits(calls=1)]:
            out=runtime(**opts,limits=cfg).run(trace([invoke("X","Y"),STOP]))
            self.assertEqual(out["reason"],"discovery_budget_refused")
        self.assertFalse(ran)
        out=runtime(**opts,limits=Limits(samples=4,features=6)).run(trace([invoke("X","Y"),STOP]))
        self.assertEqual(len(ran),2)
        self.assertEqual(out["budgets"]["discovery"],dict(samples=4,features=6,calls=2,candidates=4))

    def test_undeclared_cost_under_finite_budget_refused(self):
        out=runtime(limits=Limits(features=1000)).run(trace([invoke("X"),STOP]))
        self.assertEqual((out["metrics"]["calls"],out["reason"]),(0,"invalid_discovery_reservation"))

    def test_single_use_and_no_provider(self):
        rt=runtime()
        self.assertEqual(rt.run(None)["status"],"BLOCKED")
        with self.assertRaises(RuntimeError):
            rt.run(trace([STOP]))

    def test_source_outside_root_or_changed_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"media"
            root.mkdir()
            external=Path(d)/"outside.mp4"
            external.write_bytes(b"not a movie")
            (root/"link.mp4").symlink_to(external)
            with self.assertRaises(ValueError):
                LiveMCP(root/"link.mp4","0"*64,root)
            media=root/"changed.mp4"
            media.write_bytes(b"not a movie")
            with LiveMCP(media,"0"*64,root) as m:
                with self.assertRaises(ValueError):
                    m.overview(dict(G,source="0"*64,limit=1))
                self.assertEqual(m.stats()["opens"],0)

    def test_limits_and_decision_isolation(self):
        with self.assertRaises(ValueError):
            Limits(observations=True)
        out=runtime(limits=Limits(observations=0)).run(trace([invoke("X"),LOOK,STOP]))
        self.assertEqual(out["budgets"]["observation"]["attempts"],0)
        self.assertEqual(out["metrics"]["calls"],1)


if __name__ == "__main__":
    unittest.main()
