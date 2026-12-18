"""Regression controls, including ambiguous support, revocation and independent algorithms."""
import json
from pathlib import Path
import tempfile
import unittest

import aks_l
import fixtures
from adaptive import seal
from closure import Grant, Query, digest
from session import session


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name)/"u4.mkv"
        fixtures.render(cls.path,"u4")
        cls.grant = Grant("test-1",seal(cls.path),1)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def task(self,lane="D",**opts):
        return session(self.path,self.grant,lambda g:g==self.grant,lane,**opts)

    def test_cross_window(self):
        prior = None
        for lane in "BCDE":
            with self.task(lane) as t:
                actual = []
                for op,lo,hi in (("E",1501,1502),("E",1501,1502),("R3",0,3200),
                                 ("R4",0,3200),("R1",0,3200),("R0",901,902),
                                 ("amr",901,902),("E",32700,33800),
                                 ("E",t.pts[0],t.pts[-1]),("dacf",t.pts[0],t.pts[-1])):
                    x = t.observe(op,lo,hi)
                    self.assertEqual(x["outside"],"NOT_COMPUTED")
                    self.assertEqual(x["evidence"],"NOT_OBSERVED")
                    actual.append(digest(x["data"]))
                if lane == "C":
                    self.assertGreater(t.handoff["imported"],0)
                if t.shared:
                    self.assertGreater(t.shared.count["track_hits"],0)
                if prior:
                    self.assertEqual(prior,actual)
                prior = actual

    def test_catalogue_spatial(self):
        result = []
        for lane in "BE":
            with self.task(lane) as t:
                lo,hi = t.pts[0],t.pts[-1]
                scan = t.observe("dacf",lo,hi)
                scan["data"]["edges"].clear()
                x = t.observe("spatial",lo,hi)
                self.assertEqual(x["accounting"]["spatial_support"],len(t.pts))
                if t.shared:
                    self.assertEqual(t.shared.count["spatial_gray_hits"],len(t.pts))
                    self.assertEqual(t.shared.count["spatial_bgr_hits"],len(t.pts))
                gap = t.observe("gap",lo,hi)["data"]
                self.assertEqual(gap["source_sha256"],t.grant.source)
                self.assertTrue(gap["advisory_only"])
                result.append([digest(x["data"]),digest(gap),t.full["nomination_counts"]])
        self.assertEqual(*result)

    def test_unknown_and_aks(self):
        with self.task() as t:
            lo,hi = t.pts[0],t.pts[-1]
            for op,roi in (("custom",None),("R0",[0,0,4,4])):
                self.assertEqual(t.observe(op,lo,hi,roi=roi)["status"],"UNKNOWN")
            tb = tuple(map(int,t.meta["time_base"].split("/")))
            req = dict(sha256=t.grant.source,stream=0,time_base=list(tb),span=[lo,hi+1],
                       queries=[dict(id="a",text="control",object="a",hypothesis="a")],
                       budget=dict(broad=4,local=0,radius_pts=1,pairs=4,per_query=1),low_below=0.)
            self.assertEqual(t.locate(req)[0]["status"],"disabled")
            class Scorer:
                identity = dict(control=True)
                timeline = aks_l.Timeline(t.grant.source,0,tb,t.pts,(t.meta["width"],t.meta["height"]))
                request_sha256 = aks_l.digest(req)
                def scores(self,indices):
                    return [[0.] for _ in indices]
                def finish(self):
                    self.done=True
            s=Scorer()
            result,_ = t.locate(req,s)
            self.assertTrue(s.done and result["proposal_only"])
            self.assertGreater(result["coverage"]["unknown_frames"],0)
            self.assertEqual(len(t.state.task.task.state),0)

    def test_changed_clock_revocation_recovery(self):
        with self.task() as t:
            t.clock[2]["pts"]+=1
            with self.assertRaises(ValueError):
                t.observe("R0",0,1)
            self.assertTrue(t.closed)
        live = [True]
        with session(self.path,self.grant,lambda g:live[0],"E") as t:
            visual=t.shared
            live[0]=False
            with self.assertRaises(ValueError):
                t.observe("R0",0,1)
            self.assertTrue(t.closed)
            self.assertEqual(visual.gray.n+visual.features.n+visual.bgr.n,0)
        with self.task() as t:
            self.assertEqual(t.observe("R0",0,1)["status"],"COMPUTED")

    def test_cancel_during_preparation(self):
        from unittest.mock import patch
        import numpy as np
        from shared import Shared
        retained = []
        def abort(visual):
            retained.append(visual)
            visual.gray[0] = np.zeros((8,8),np.uint8)
            raise ValueError("cancel preparation")
        with patch.object(Shared,"prepare",abort), self.assertRaisesRegex(ValueError,"cancel preparation"):
            with self.task("E"):
                self.fail("a failed preparation must never yield")
        self.assertIsNone(retained[0].state)
        self.assertFalse(retained[0].gray.map)

    def test_memory_and_revised_file(self):
        with self.task() as t:
            t.state.task.task.limit = 1
            with self.assertRaises(MemoryError):
                t.observe("R0",t.pts[0],t.pts[-1])
            self.assertTrue(t.closed)
        other = Path(self.tmp.name)/"revised.mkv"
        other.write_bytes(self.path.read_bytes())
        with session(other,self.grant,lambda g:True) as t:
            other.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                t.observe("R0",0,1)
            self.assertTrue(t.closed)

    def test_native_to_shared(self):
        for lane in "DE":
            with self.task("C") as t:
                q = ("R0", t.pts[0],t.pts[7])
                first = t.observe(*q)
                imported = t.promote(lane)
                self.assertGreater(imported["imported"],0)
                self.assertTrue(t.shared.gray.n)
                again = t.observe(*q)
                self.assertEqual(again["data"],first["data"])
                self.assertEqual(again["accounting"]["new"],0)
                self.assertEqual(again["accounting"]["reused"],imported["imported"])
                self.assertEqual(t.shared.count["relation_emitted"],0)
                x = t.observe("R3",q[1],q[2])
                self.assertGreater(t.shared.count["gray_hits"],0)
                ref,_ = t.native(Query(t.grant.source,0,t.meta["time_base"],
                                                             q[1],q[2],"R3"))
                self.assertEqual(digest(x["data"]),digest(ref))

    def test_vfr(self):
        src = Path(self.tmp.name)/"vfr.mkv"
        fixtures.render(src,"vfr")
        grant = Grant("test-2",seal(src),3)
        prior = None
        for lane in "BD":
            with session(src,grant,lambda g:g==grant,lane) as t:
                if t.shared:
                    t.shared.gray.limit = 1
                    t.shared.features.limit = 1
                p = t.pts
                values = [digest(t.observe(op,p[0],p[-1])["data"]) for op in ("R3","E")]
                if prior:
                    self.assertEqual(values,prior)
                prior = values


if __name__ == "__main__":
    unittest.main()
