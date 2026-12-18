"""Mechanism and fault regressions, not timed. Uses exact old U4 control."""
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

from adaptive import Adaptive,ClockLease,State,Tap
from closure import Grant,Query,bind,project,wire

MEDIA=None

class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from evidenweft_runtime import index_full_source,relations as rel
        from measurements import tree
        cls.r=rel
        cls.rt=tree()
        cls.path=MEDIA.resolve()
        cls.meta,cls.clock=rel.probe_source(cls.path)
        assert cls.meta["sha256"]=="2396db6d48ebaa888006f9cb4dd5e1bc5b93da082e47493bd1131fca71c76571"
        cls.g=Grant("candidate-proof-0",cls.meta["sha256"],1)
        cls.temp=tempfile.TemporaryDirectory()
        cls.out=Path(cls.temp.name)
        index_full_source(cls.path,cls.out,runtime_root=cls.rt)
        cls.q=Query(cls.g.source,0,"1/1000",1501,1502,"E")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def fresh(self,mode="warm"):
        return State(self.path,self.meta,self.clock,self.g,lambda:self.native()[0],mode)

    def native(self,q=None,tap=None,takes=None):
        req={} if q is None else dict(source_binding=(self.meta,self.clock),
                bounds_pts=[q.start_pts,q.end_pts],enabled=(q.channel,),
                enabled_evolution_arms=("R3","R4") if q.channel=="E" else None)
        if takes is not None:req.update(shared_rasters=takes[0],shared_grays=takes[1])
        receipt=(tap.run if tap else self.r.compute_relations)(self.path,self.out,runtime_root=self.rt,**req)
        return json.loads(gzip.decompress((self.out/"measurements.json.gz").read_bytes())),receipt

    def test_native_tap_exact_first_then_successful_import(self):
        a,rx=self.native(self.q)
        tap=Tap(self.r,capture=True,grant=self.g)
        pools=({}, {})
        b,ry=self.native(self.q,tap,pools)
        self.assertEqual(wire(a),wire(b))
        self.assertEqual(wire(rx),wire(ry))
        s=self.fresh()
        try:
            report=s.take(self.q,tap,b,*pools)
            self.assertEqual((report["captured"],report["imported"],report["outside_request_roots"]),
                             (31,31,12))
            self.assertEqual((report["bgr"],report["gray"]),(17,17))
            again,stats,_=s.evaluate(self.q)
            self.assertEqual((stats["new"],stats["emitted"]),([],0))
            self.assertEqual(wire(again),wire(project(a,self.q)))
            w=Query(self.g.source,0,"1/1000",800,2200,"E")
            broad,metrics,_=s.evaluate(w)
            self.assertEqual((metrics["new"],metrics["reused"]),([],31))
            self.assertEqual(wire(broad),wire(project(self.native(w)[0],w)))
        finally:
            s.close()

    def test_missing_native_state_fails_without_commit(self):
        t=Tap(self.r,capture=True,grant=self.g)
        real,_=self.native(self.q,t)
        s=self.fresh()
        try:
            minimal,_,_=s.task.plan.roots(self.q)
            dropped=next(iter(minimal))
            old=t.rows.pop(dropped)
            with self.assertRaises(ValueError):
                s.take(self.q,t,real)
            self.assertFalse(s.task.task.state)
            t.rows[dropped]=old
            t.grant=Grant("wrong",self.g.source,self.g.epoch)
            with self.assertRaisesRegex(ValueError,"foreign native run"):
                s.take(self.q,t,real)
            self.assertFalse(s.task.task.state)
            t.grant=self.g
            after,*_=t.binding
            self.assertEqual(after,self.path)
            t.support.remove(dropped[0])
            with self.assertRaises(ValueError):
                s.take(self.q,t,real)
            self.assertFalse(s.task.task.state)
        finally:
            s.close()

    def test_feature_state_matches_rows_with_visual_eviction(self):
        out=[]
        for mode in ("rows","warm","features"):
            s=self.fresh(mode)
            try:
                s.visual.bgr.limit=7*320*192*3+1000
                s.visual.gray.limit=7*320*192+1000
                seq=[self.q,Query(self.g.source,0,"1/1000",800,2200,"E"),
                       Query(self.g.source,0,"1/1000",900,2300,"R3")]
                points=[wire(s.evaluate(q)[0]) for q in seq]
                out.append(points)
                if mode!="rows":
                    self.assertGreater(s.visual.bgr.evictions,0)
                if mode=="features":
                    self.assertGreater(s.visual.count["feature_hits"],0)
                self.assertLessEqual(s.visual.bgr.n,s.visual.bgr.limit)
            finally:
                s.close()
        self.assertEqual(out[0],out[1])
        self.assertEqual(out[1],out[2])

    def test_explicit_remaining_reuses_and_respects_budget(self):
        s=self.fresh()
        try:
            small=s.complete_remaining((800,2200),("R0","R4"),max_new_roots=0)
            self.assertEqual(small["status"],"NOT_COMPUTED")
            self.assertFalse(s.task.task.state)
            got=s.complete_remaining((800,2200),("R0","R4"),max_new_roots=100)
            self.assertEqual(got["status"],"MEASURED")
            for row in got["results"]:
                q=Query(self.g.source,0,"1/1000",800,2200,row["channel"])
                self.assertEqual(wire(row["rows"]),wire(project(self.native(q)[0],q)))
            again=s.complete_remaining((800,2200),("R0","R4"),max_new_roots=0)
            self.assertEqual([row["new"] for row in again["results"]],[0,0])
        finally:
            s.close()

    def test_adviser_requires_past_expansion_and_resources(self):
        from types import SimpleNamespace
        pseudo=SimpleNamespace(task=SimpleNamespace(clock=[dict(seconds=i) for i in range(5)]))
        pseudo.missing=lambda channel,roots:roots
        policy=Adaptive()
        h=[(0,1),(1,2),(2,3),(3,4)]
        self.assertEqual(policy.explain(pseudo,self.q,set(h[:3]),set(h),{0,1,2,3,4})["action"],"local")
        policy.hist=[dict(channel="E",roots=set(h[:k]),root_ns=200,units=2*k,
                          decoder_ns=1500,emitted=2,fixed_ns=1000) for k in (1,2)]
        self.assertEqual(policy.explain(pseudo,self.q,set(h[:3]),set(h),{0,1,2,3,4})["action"],
                         "complete_window")
        self.assertEqual(policy.explain(pseudo,self.q,set(h[:3]),set(h),set())["action"],"local")
        self.assertEqual(policy.explain(pseudo,self.q,set(h[:2]),set(h),{0,1,2,3,4})["action"],"local")

    def test_clock_lease_equivalence_and_grant_rejection(self):
        lease=ClockLease(self.r,self.path,self.g.source)
        self.assertEqual(lease.snapshot(),(self.meta,self.clock))
        s=State(self.path,self.meta,self.clock,self.g,lambda:self.native()[0],clock_lease=lease)
        try:
            baseline=self.native(self.q)[0]
            self.assertEqual(wire(s.evaluate(self.q)[0]),wire(project(baseline,self.q)))
            with self.assertRaisesRegex(ValueError,"crossed task"):
                lease.use(self.path,Grant("foreign",self.g.source,self.g.epoch))
            with self.assertRaisesRegex(ValueError,"clock grant"):
                lease.use(self.path,Grant("candidate-proof-0","foreign",self.g.epoch))
        finally:s.close()

    def test_tiny_native_state_cap_does_not_change_native_output(self):
        expected,_=self.native(self.q)
        tap=Tap(self.r,capture=True,grant=self.g,limit=1)
        out,_=self.native(self.q,tap)
        self.assertEqual(wire(expected),wire(out))
        self.assertTrue(tap.truncated)
        self.assertEqual(tap.rows,{})
        s=self.fresh()
        try:
            with self.assertRaisesRegex(ValueError,"export exceeds"):
                s.take(self.q,tap,out)
            self.assertFalse(s.task.task.state)
        finally:
            s.close()

if __name__=="__main__":
    MEDIA=Path(sys.argv.pop())
    bind()
    unittest.main()
