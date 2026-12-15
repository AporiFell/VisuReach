"""Run explicitly enabled suites only; no downloaded or archived inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from . import RuntimeAdapters


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.p = Path(cls.tmp.name) / "fixture.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=128x96:rate=5:duration=3.2",
                        "-threads","1","-c:v","libx264","-pix_fmt","yuv420p",
                        "-video_track_timescale","1000",str(cls.p)],check=True)
        cls.grant = dict(scope="whole_clip:0", source=sha256(cls.p.read_bytes()).hexdigest(), task_id="test")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def request(self, key, q=None, k=4):
        return dict(self.grant,algorithm=key,query=json.dumps({"grid":8} if q is None else q),
                    limit=k,call_id="c1")

    def test_shared_address_cache_and_explicit_points(self):
        with RuntimeAdapters(self.p,self.grant) as x:
            delta = x.algorithms()["delta"]
            out = delta(self.request("delta"))
            self.assertEqual(out["support"], list(range(0,16,2)))
            q = self.request("delta", {"points":[0,1,4,6]})
            self.assertEqual(delta(q)["support"], [0,1,4,6])
            self.assertEqual((x.m["decoded_frames"],x.m["rgb_hits"],x.m["probes"]),(9,3,1))
            for item in out["candidates"]:
                self.assertEqual(item["pts"],item["ordinal"]*200)
            self.assertTrue(out["proposal_only"])
            self.assertIsNone(out["first_delta"])
        with self.assertRaises(ValueError):
            delta(q)

    def test_grant_immutability_and_fail_closed(self):
        with RuntimeAdapters(self.p,self.grant) as x:
            run = x.algorithms()["delta"]
            for key in ("scope","source","task_id","algorithm"):
                with self.assertRaises(ValueError):
                    run({**self.request("delta"),key:"changed"})
            self.assertEqual(x.m["probes"],0)
            for q in ({"points":[0,1],"grid":2},{"points":[False]},{"points":[1,1]},
                      {"grid":0},{"grid":257},{"points":[0,17]},{"bounds_pts":[0,200]}):
                with self.assertRaises(ValueError):
                    run(self.request("delta",q))
            with self.assertRaises(ValueError):
                run(dict(self.request("delta"),query='{"grid":2,"grid":3}'))

    def test_stale_revision_destroys_state(self):
        p = Path(self.tmp.name)/"revision.mp4"
        shutil.copyfile(self.p,p)
        with RuntimeAdapters(p,self.grant) as x:
            run = x.algorithms()["delta"]
            run(self.request("delta"))
            self.assertGreater(x.stats()["rgb_bytes"],0)
            with p.open("ab") as f:
                f.write(b"rev2")
            with self.assertRaises(ValueError):
                run(self.request("delta"))
            self.assertEqual(x.stats()["rgb_bytes"],0)

    def test_retention_does_not_change_request(self):
        checks = []
        for opt in (dict(reuse=False),dict(capacity=0),dict(capacity=4<<20)):
            with RuntimeAdapters(self.p,self.grant,**opt) as x:
                run = x.algorithms()["delta"]
                for _ in range(2):
                    result = run(self.request("delta"))
                    checks.append(result["candidates"])
                self.assertEqual(x.m["decoded_frames"],8 if x.capacity and x.reuse else 16)
        self.assertTrue(all(item==checks[0] for item in checks))

    @unittest.skipUnless(os.getenv("Q5_EW"),"requires pinned EvidenWeft")
    def test_r0_links_and_refinement(self):
        with RuntimeAdapters(self.p,self.grant,ew_root=os.environ["Q5_EW"]) as x:
            alg = x.algorithms()
            alg["delta"](self.request("delta"))
            out = alg["ew"](self.request("ew"))
            self.assertEqual(x.m["rgb_hits"],8)
            self.assertEqual(x.m["pair_calls"],7)
            for c in out["candidates"]:
                link = c["route"]
                self.assertEqual(len(link["source_frame_ids"]),2)
                self.assertEqual(link["physical_identity"],"unknown")
                self.assertIn(self.grant["source"],link["root"])
            q = self.request("amr",dict(bounds_pts=[200,600],roi=[0,0,8,8]))
            area = alg["amr"](q)
            self.assertEqual(area["automatic_attachments"],0)
            self.assertEqual([c["pts"] for c in area["candidates"]],[200,400,600])
            self.assertEqual(x.m["decoder_starts"],1)
            with self.assertRaises(ValueError):
                alg["amr"](self.request("amr",dict(roi=[0,0,130,100])))

    @unittest.skipUnless(os.getenv("Q5_PL"),"requires pinned PrediLoom")
    def test_plan_never_executes_or_uses_disabled_algorithms(self):
        with RuntimeAdapters(self.p,self.grant,pl_root=os.environ["Q5_PL"]) as x:
            old_delta = x.algorithms()["delta"]
            x.restrict(["prediloom"])
            out = x.algorithms()["prediloom"](self.request("prediloom",{"goals":["change"]}))
            self.assertEqual(out["plan"],[])
            self.assertEqual(x.m["probes"],0)
            with self.assertRaises(ValueError):
                old_delta(self.request("delta"))
        with RuntimeAdapters(self.p,self.grant,pl_root=os.environ["Q5_PL"]) as x:
            out = x.algorithms()["prediloom"](self.request("prediloom",{"goals":["change"]}))
            self.assertEqual(out["plan"],["delta"])
            self.assertEqual(x.m["decoder_starts"],0)

    @unittest.skipUnless(os.getenv("Q5_WEIGHTS") and os.getenv("Q5_AKS"),"requires pinned CLIP and AKS")
    def test_live_semantic_chain(self):
        with RuntimeAdapters(self.p,self.grant,weights=os.environ["Q5_WEIGHTS"],
                             aks_root=os.environ["Q5_AKS"]) as x:
            alg = x.algorithms()
            q = dict(grid=8,texts=["a color test pattern","a moving object"])
            alg["delta"](self.request("delta"))
            outputs = []
            for name in ("qcsf","events","aks"):
                req = self.request(name,q,k=8)
                self.assertEqual(x.costs()[name](req), dict(samples=8,features=16))
                out = alg[name](req)
                self.assertEqual(len(out["candidates"]),len({r["id"] for r in out["candidates"]}))
                self.assertEqual(sum(len(r["nominations"]) for r in out["candidates"]),8)
                self.assertEqual(out["status"],"UNKNOWN")
                outputs.append(out)
            self.assertEqual(len({r["field_sha256"] for r in outputs}),1)
            self.assertEqual((x.m["probes"], x.m["model_loads"], x.m["decoded_frames"],
                              x.m["image_encodings"],x.m["feature_hits"],x.m["selector_starts"]),
                             (1,1,8,8,16,1))
            revised = dict(points=[0,1,6,10,14],texts=["a third question","a moving object"])
            out = alg["qcsf"](self.request("qcsf",revised,k=8))
            self.assertEqual(out["support"],revised["points"])
            self.assertEqual((x.m["image_encodings"],x.m["text_encodings"]),(9,3))
            for row in out["candidates"]:
                self.assertEqual(row["pts"],row["ordinal"]*200)


if __name__ == "__main__":
    unittest.main()
