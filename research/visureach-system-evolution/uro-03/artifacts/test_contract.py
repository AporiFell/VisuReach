"""Adversarial contract checks and real pinned EW host diagnostics."""
from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from lease import Checkpoint, ReuseCheckpoint, Scope, Identity, CacheKey, Store
from checkpoint import source_digest
from test_checkpoint import moving


class Contract(unittest.TestCase):
    def setUp(self):
        self.now = 10
        self.live = True
        self.scope = Scope("job", "grant", ("content", "revision", 0))
        self.ident = Identity("rgb24", self.scope.source, ((0,1),(1,3)), ("processor", "fp32"))
        self.key = CacheKey(self.ident,"v1")
        self.other = CacheKey(replace(self.ident,kind="bgr24"),"v1")
        self.store = Store(self.scope, 2, lambda:self.live, ttl_ns=5, now=lambda:self.now)
        self.assertTrue(self.store.put(self.scope,self.key,(b"a",b"b"),"c1"))

    def test_key_vs_grant(self):
        s = self.store
        for owner in [replace(self.scope,task="next"),replace(self.scope,grant="other")]:
            with self.assertRaises(ValueError), s.borrow(owner,self.key,"c2"):
                pass
        with self.assertRaises(ValueError), s.borrow(self.scope,CacheKey(
                replace(self.ident,source=("content","other",0)),"v1"),"c2"):
            pass
        for key in [self.other,replace(self.key,schema="v2"),CacheKey(
                replace(self.ident,support=((1,3),(0,1))),"v1"),CacheKey(
                replace(self.ident,recipe=("processor","fp16")),"v1")]:
            with s.borrow(self.scope,key,"c2") as got:
                self.assertIsNone(got)
        for wrong in [(),(True,),(1.0,),([],),(None,)]:
            with self.assertRaises(ValueError):
                replace(self.ident,support=wrong)
        with self.assertRaises(ValueError):
            s.put(self.scope,self.other,(bytearray(b"a"),),"c3")
        with s.borrow(self.scope,self.key,"c4") as got:
            self.assertEqual(got,(b"a",b"b"))
        with self.assertRaises(ValueError):
            s.put(self.scope,self.key,(b"a",b"c"),"c5")
        self.assertEqual(s.payload,0)

    def test_ttl_and_nested_pins(self):
        s = self.store
        with s.borrow(self.scope,self.key,"c2"):
            self.now=14
            with s.borrow(self.scope,self.key,"c3"):
                self.assertEqual(s.pins[self.key],2)
                self.assertFalse(s.put(self.scope,self.other,(b"1",),"c3"))
                self.now=15
                with s.borrow(self.scope,self.key,"c4") as got:
                    self.assertIsNone(got)
            self.assertEqual(s.payload,2)
            self.assertFalse(s.put(self.scope,self.key,(b"a",b"b"),"c5"))
        self.assertEqual(s.payload,0)
        self.assertEqual(s.stats["reclaimed_after_release"],1)
        self.assertEqual(s.stats["expired"],1)

    def test_revoke_while_pinned(self):
        s = self.store
        with s.borrow(self.scope,self.key,"c2"):
            self.live = False
            with self.assertRaises(ValueError),s.borrow(self.scope,self.key,"c3"):
                pass
            self.assertTrue(s.closed and s.payload==2)
        self.assertFalse(s.pins or s.payload)
        self.live=True
        with self.assertRaises(ValueError):
            s.put(self.scope,self.key,(b"1",),"c4")

    def test_metadata_and_events(self):
        s = Store(self.scope, 2, lambda:True, metadata_cap=1)
        self.assertFalse(s.put(self.scope,self.key,(b"a",),"c1"))
        self.assertEqual((s.payload,s.metadata),(0,0))
        s = Store(self.scope,2,lambda:True,event_cap=1)
        s.put(self.scope,self.key,(b"a",),"c1")
        for i in range(4):
            with s.borrow(self.scope,self.key,"reader") as planes:
                self.assertEqual(planes,(b"a",))
        self.assertEqual(len(s.events),1)
        self.assertEqual(s.stats["dropped_events"],3)
        self.assertGreater(s.metadata,0)
        s.close()
        self.assertEqual(s.metadata,0)

    def test_immutable_and_eviction(self):
        import numpy as np
        s = self.store
        with s.borrow(self.scope,self.key,"c2") as got:
            with self.assertRaises(ValueError):
                np.frombuffer(got[0],np.uint8).setflags(write=True)
        self.assertFalse(s.put(self.scope,self.other,(b"123",),"c3"))
        self.assertEqual(s.payload,2)
        self.assertTrue(s.put(self.scope,self.other,(b"1",),"c4"))
        self.assertEqual(s.stats["evictions"],1)
        with s.borrow(self.scope,self.key,"c5") as got:
            self.assertIsNone(got)
        self.assertLessEqual(s.stats["peak_retained"],s.capacity)
class Native(unittest.TestCase):
    def test_mixed_fine_with_unmodified_temporal_fallback(self):
        from lease import Checkpoint
        def measure(cp):
            with cp:
                self.assertEqual(self.call(cp,"c1"),17)
                def ask(cid, **q):
                    return cp._dispatch(dict(self.grant, algorithm="fine",call_id=cid,
                                             query=json.dumps(q),limit=32))
                empty = ask("c2",bounds_pts=[1,199],roi=[0,0,160,120])
                self.assertEqual((empty["status"],empty["candidates"]), ("NOT_SAMPLED",[]))
                temporal = ask("c3",bounds_pts=[200,400])
                cov = temporal["receipt"]["coverage"]
                self.assertEqual(cov["ranking_scope"],"whole_index_time_projection")
                self.assertEqual(cov["output_pts"],[200,400])
                self.assertEqual(cov["support_pts"],list(range(0,3201,200)))
                self.assertIsNone(cov["parity_with_demand_index"])
                self.assertEqual(cp.metrics["full_builds"],1)
                self.assertEqual(self.call(cp,"c4"),0 if hasattr(cp,"raster_store") else 17)
                return empty, temporal
        stock = Checkpoint(self.video,self.grant,allowed_root=self.video.parent,
                           enable=("fine",), observer=False,ew_root=os.environ["Q5_EW"])
        self.assertEqual(measure(stock),measure(self.owner()))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.video = moving(Path(tmp.name)/"move.mkv")
        self.grant = dict(task_id="test",scope="whole:stream0:v1",source=source_digest(self.video))

    def owner(self, **kw):
        return ReuseCheckpoint(self.video, self.grant, allowed_root=self.video.parent,
            enable=("fine",), observer=False, ew_root=os.environ["Q5_EW"],raster_cap=4<<20, **kw)

    def call(self, cp, cid):
        result = cp._dispatch(dict(self.grant, algorithm="fine",call_id=cid,limit=32,
            query=json.dumps(dict(bounds_pts=[0,1000],roi=[0,0,160,120]))))
        return result["receipt"]["stage_counts"]["raster_emitted_by_decoder"]

    def empty(self, cp):
        self.assertFalse(cp.raster_store.pins or cp.raster_store.payload)

    def test_retry_after_native_completion_fault(self):
        with self.owner() as cp:
            self.assertEqual(self.call(cp,"c1"),17)
            import evidenweft_runtime.indexing as ix
            original = ix.index_demand_source
            def fail(*args,**kw):
                receipt = original(*args,**kw)
                self.assertEqual(receipt["stage_counts"]["raster_emitted_by_decoder"],0)
                raise RuntimeError("after pinned EW, before handoff")
            with patch.object(ix,"index_demand_source",fail):
                with self.assertRaisesRegex(RuntimeError,"pinned EW"):
                    self.call(cp,"c2")
            self.empty(cp)
            self.assertNotIn("c2",cp.measures.artifacts)
            self.assertEqual(self.call(cp,"c3"),17)
            self.assertEqual(self.call(cp,"c4"),0)
        self.empty(cp)
        with self.owner() as fresh:
            self.assertEqual(self.call(fresh,"c1"),17)

    def test_revoke_and_cancel_at_handoff(self):
        for mode in ("cancel","revoke"):
            live = [True]
            with self.owner(authorize=lambda req:live[0]) as cp:
                self.assertEqual(self.call(cp,"c1"),17)
                import evidenweft_runtime.indexing as ix
                original = ix.index_demand_source
                def stop(*args,**kw):
                    receipt = original(*args,**kw)
                    self.assertTrue(cp.raster_store.pins)
                    if mode == "cancel":
                        cp.cancel()
                    else:
                        live[0] = False
                    return receipt
                with patch.object(ix,"index_demand_source",stop):
                    with self.assertRaisesRegex(ValueError,"denied"):
                        self.call(cp,"c2")
                self.empty(cp)
                self.assertTrue(cp.revoked and cp.raster_store.closed)
                self.assertNotIn("c2",cp.measures.artifacts)
                live[0] = True
                with self.assertRaises(ValueError):
                    cp.artifact("c1","catalog.json")
                with self.assertRaises(ValueError):
                    self.call(cp,"c3")

    def test_replaced_source(self):
        with self.owner() as cp:
            self.assertEqual(self.call(cp,"c1"),17)
            # Identical bytes at a new inode must still invalidate the old binding.
            replacement = self.video.with_name("other.mkv")
            replacement.write_bytes(self.video.read_bytes())
            replacement.replace(self.video)
            with self.assertRaises(ValueError):
                self.call(cp,"c2")
            self.assertTrue(cp.revoked)
            self.empty(cp)


if __name__ == "__main__":
    unittest.main()
