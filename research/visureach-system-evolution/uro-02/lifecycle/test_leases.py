"""Trusted-host fault injection, separate from complete MCP performance runs."""
from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import numpy as np

from leases import LeasingCheckpoint, TaskStore, Window
from checkpoint import source_digest
from test_checkpoint import moving


class Isolation(unittest.TestCase):
    def test_readonly_and_matching(self):
        a = Window(("task","sha","scope"),(1,),0,"1/90000",(1,1),("ff",),
                   ("rgb24",),(1,1,3),((0,17),))
        other = [replace(a,**kw) for kw in [
            dict(grant=("other","sha","scope")),dict(grant=("task","new","scope")),
            dict(grant=("task","sha","changed")),dict(source_stamp=(2,)),
            dict(stream=1),dict(time_base="1/90001"),dict(native=(2,2)),
            dict(decoder=("ff2",)),dict(recipe=("bgr24",)),dict(shape=(1,2,3)),
            dict(support=((0,18),)),dict(support=((1,17),)),dict(support=((0,17),(1,20)))]]
        store = TaskStore(3)
        src = {("rgb24",0):np.ones(a.shape,dtype=np.uint8)}
        store.publish(a,src,"before")
        src["rgb24",0].fill(0)
        with store.borrow(other,"diff") as pool:
            self.assertFalse(pool)
        with store.borrow([a],"after") as pool:
            pixels = pool["rgb24",0]
            self.assertEqual(int(pixels.sum()),3)
            with self.assertRaises(ValueError):
                pixels.setflags(write=True)
            store.publish(other[0],src,"busy")
            self.assertIn(a,store.entries)
            self.assertEqual(store.stats["busy_bypass"],1)
        self.assertFalse(pool or store.pins)
        store.publish(other[0],src,"later")
        self.assertEqual(store.stats["evict"],1)
        store.clear(close=True)
        with self.assertRaises(ValueError):
            with store.borrow([a],"late"):
                pass


class Native(unittest.TestCase):
    def test_mixed_fine_with_unmodified_temporal_fallback(self):
        from leases import Checkpoint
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
                self.assertEqual(self.call(cp,"c4"),0 if hasattr(cp,"store") else 17)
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
        return LeasingCheckpoint(self.video, self.grant, allowed_root=self.video.parent,
            enable=("fine",), observer=False, ew_root=os.environ["Q5_EW"],raster_cap=4<<20, **kw)

    def call(self, cp, cid):
        result = cp._dispatch(dict(self.grant, algorithm="fine",call_id=cid,limit=32,
            query=json.dumps(dict(bounds_pts=[0,1000],roi=[0,0,160,120]))))
        return result["receipt"]["stage_counts"]["raster_emitted_by_decoder"]

    def empty(self, cp):
        self.assertFalse(cp.store.pins or cp.store.payload or cp.store.entries)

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
                    self.assertTrue(cp.store.pins)
                    if mode == "cancel":
                        cp.cancel()
                    else:
                        live[0] = False
                    return receipt
                with patch.object(ix,"index_demand_source",stop):
                    with self.assertRaisesRegex(ValueError,"denied"):
                        self.call(cp,"c2")
                self.empty(cp)
                self.assertTrue(cp.revoked and cp.store.closed)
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
