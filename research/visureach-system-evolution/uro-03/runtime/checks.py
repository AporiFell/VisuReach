"""Run recorded checks without model weights; --live adds trusted-host controls."""
from pathlib import Path
import sys, os
import unittest
from admission import Backfill, Job, MIB
from summary import load, samples


class Controls(unittest.TestCase):
    def test_skipped_once_and_draining(self):
        q=Backfill(2,7)
        for task,charge in zip("abcd",(6,6,1,1)):
            q.enqueue(Job(task,charge))
        self.assertEqual(q.choose(0).task,"a")
        self.assertEqual(q.choose(0).task,"c")
        self.assertEqual(q.cancel("a"),"DRAINING")
        self.assertEqual(q.reserved,7)
        q.reaped("c",success=True)
        self.assertIsNone(q.choose(0))
        self.assertEqual(q.reaped("a",success=True),"CANCELLED")
        self.assertEqual(q.choose(0).task,"b")

    def test_sample_pressure(self):
        q=Backfill(2,704*MIB,adaptive=True)
        for task,n in zip("abc",(336,336,224)):
            q.enqueue(Job(task,n*MIB))
        self.assertEqual(q.choose(0).task,"a")
        self.assertIsNone(q.choose(120*MIB))
        self.assertIsNone(q.choose(257*MIB))
        self.assertEqual(q.choose(172*MIB).task,"c")

    def test_schedule(self):
        from bench import validate
        s=load("schedule")
        self.assertEqual(len(s["rows"]),10)
        self.assertEqual(validate(s["rows"]),30)
        c=s["cancellation"]
        self.assertEqual(c["events"][2],["heavy1","CANCELLED",0])
        self.assertNotIn("check",c["jobs"]["heavy1"])
        self.assertGreater(c["jobs"]["heavy1"]["signal_to_reap_ns"],0)
        self.assertEqual(c["jobs"]["heavy2"]["check"]["evolution"],28)

    def test_session_boundary(self):
        rows=load("processes")["rows"]
        self.assertEqual(len(rows),6)
        refs={}
        for row in rows:
            tasks=list(samples([row]))
            self.assertEqual(len(tasks),2)
            self.assertEqual([t["loads"] for t in tasks],[1,int(row["arm"]!="bounded")])
            for t in tasks:
                self.assertEqual(t["release_bytes"],0)
                self.assertEqual(t["store"]["hits"],3)
                self.assertEqual(t["store"]["releases"],3)
                self.assertEqual(t["adapter"]["image_encodings"],16)
                self.assertEqual(t["proof"]["semantic_support"],"requires_independent_review")
                self.assertGreater(t["lifecycle"]["verify_assets_ns"],0)
                key=(t["proof"],t["output_sha256"])
                self.assertEqual(refs.setdefault(t["task"],key),key)

    def test_whole_batches(self):
        rows=load("numeric")
        self.assertEqual(len(rows),6)
        ref={}
        for row in rows:
            checks=[c for t in row["tasks"] for c in t["rounds"]]
            self.assertEqual(len(checks),26)
            self.assertEqual(sum(c["scores"] for c in checks),455)
            if row["arm"]=="historical_unsafe":
                continue
            for task in row["tasks"]:
                digests=[c["output"] for c in task["rounds"]]
                self.assertEqual(ref.setdefault(task["case"],digests),digests)
                self.assertEqual(task["retained_after"],0)
                self.assertLessEqual(task["store"].get("peak_retained",0),task["cap"])
                self.assertEqual(task["store"].get("hits"),task["store"].get("releases"))
                for c in task["rounds"]:
                    self.assertTrue(c["exact"] and not c["changed"] and not c["queue_changed"])
                    if "coffee" in c:
                        self.assertEqual(min(c["coffee"],key=lambda v:v[2])[0],91)

    def test_reproduce_known_negative(self):
        # Machine-specific observed counterexample, not a portable requirement.
        for row in load("numeric"):
            if row["arm"]=="historical_unsafe":
                coffee=row["tasks"][0]["rounds"][1]["coffee"]
                self.assertEqual(min(coffee,key=lambda v:v[2])[0],196)

    def test_contract_recheck(self):
        from hashlib import sha256
        rec=load("contract-recheck")
        latest=Path(__file__).resolve().parents[1]/"artifacts"/"contract.py"
        self.assertEqual(sha256(latest.read_bytes()).hexdigest(),rec["contract_sha256"])
        for arm,row in rec["paired"].items():
            ref=next(r for r in load("numeric") if r["arm"]==arm)
            for a,b in zip(row["tasks"],ref["tasks"],strict=True):
                self.assertEqual(a["hashes"],[c["output"] for c in b["rounds"]])
                self.assertEqual(a["batches"],b["batches"])
                self.assertEqual(a["retained_after"],0)
        self.assertFalse(load("revoke")["model_retained"])
        self.assertEqual(load("revoke")["remaining_bytes"],0)

    def test_padding(self):
        data=load("padding")
        self.assertTrue(data["drift_refused"])
        rows=data["rows"]
        self.assertEqual([r["shape"] for r in rows[:6]],[[1,6],[2,6],[2,6],[2,13],[2,13],[2,13]])
        self.assertEqual([r["digest"] for r in rows[:6]],[r["digest"] for r in rows[::-1][:6]])
        self.assertNotEqual(rows[0]["digest"],rows[1]["digest"])
        self.assertNotEqual(rows[1]["digest"],rows[5]["digest"])
        self.assertEqual(rows[3]["digest"],rows[5]["digest"])


def live():
    from tempfile import TemporaryDirectory
    from lifecycle import Guarded, Pool, require
    from processes import prepare
    from checkpoint import Limits
    import json
    with TemporaryDirectory() as d:
        path,meta=prepare("short",Path(d))
        grant=dict(task_id="cancel-lease",source=meta["source"],scope="stream0:v1")
        pool=Pool(os.environ["Q5_WEIGHTS"],resident=True)
        allowed=True
        def provider(view):
            nonlocal allowed
            if view["history"]:
                require(cp.store.payload>0 and cp.store.stats["publish"]==2,"no live cache")
                allowed=False
            return dict(calls=[dict(algorithm="qcsf",query=json.dumps(dict(points=[0,1],text="test")),
                        limit=2,gap="Locate",expect="discovery")])
        with Guarded(path,grant,policy="fast_exact",pool=pool,weights=pool.weights,allowed_root=Path(d),
                     enable=["qcsf"],observer=False,authorize=lambda r:allowed) as cp:
            cp.run("Locate",provider,limits=Limits(calls=2,observations=0))
        require(cp.revoked and not pool.bundle and cp.store.closed and not cp.store.pins and
                not cp.store.payload and not cp.adapters.model and cp.adapters.m["locator_calls"]==1,"leak")
        pool.close()
        print(json.dumps(dict(revoked=cp.revoked,loads=cp.timers["loads"],calls=cp.adapters.m["locator_calls"],
                   store=dict(cp.store.stats),remaining_bytes=cp.store.payload,model_retained=bool(pool.bundle))))


if __name__=="__main__":
    if "--live" in sys.argv:
        live()
    else:
        unittest.main()
