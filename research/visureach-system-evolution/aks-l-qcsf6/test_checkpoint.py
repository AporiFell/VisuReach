"""Local controls. Real files and dependencies; skipped optional lanes are not passes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from checkpoint import Checkpoint, Limits, trace, source_digest, kernel
from integrated import fixture

EW, PL, WEIGHTS, AKS, RUST = [os.environ.get("Q5_"+n) for n in ("EW","PL","WEIGHTS","AKS","RUST")]
STOP = dict(stop="UNKNOWN", reason="Independent review required")
REF = dict(call_id="c1",id="0")
LOOK = dict(inspect=[REF],gap="Missing original",expect="Verified pixels")


def ask(name, limit=4, **q):
    return dict(calls=[dict(algorithm=name,query=json.dumps(q),limit=limit,
                            gap="Missing "+name,expect="Bounded output only")])


def moving(path):
    import numpy as np
    rng = np.random.default_rng(10)
    a,b = rng.integers(30,240,(2,26,26,3),dtype=np.uint8)
    canvas = rng.integers(12,30,(192,320,3),dtype=np.uint8)
    clips = []
    for i in range(17):
        shift = 4*min(i,16-i)
        frame = canvas.copy()
        frame[65:91,80+shift:106+shift] = a
        frame[74:100,181-shift:207-shift] = b
        clips.append(frame.tobytes())
    subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-s","320x192","-pix_fmt","rgb24",
                   "-r","5","-i","-","-c:v","ffv1","-threads","1","-fflags","+bitexact",path],
                   input=b"".join(clips), check=True)
    return path


class CheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.video = fixture(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def cp(self, *names, path=None, **kw):
        path = path or self.video
        grant = dict(task_id="q6-test",source=source_digest(path),scope="whole:stream0:v1")
        return Checkpoint(path,grant,allowed_root=self.root,enable=names,**kw)

    def run_steps(self, cp, *actions, limits=Limits()):
        r = cp.run("Inspect",trace([*actions,STOP]),limits=limits,mode="regression")
        self.assertEqual(r["reason"],STOP["reason"])
        self.assertTrue(all(h["error"] is None for h in r["view"]["history"]),r["decisions"])
        return r

    def test_mcp_navigation_verification_parallel_and_graph(self):
        root = source_digest(self.video)+":0:0:1/1000"
        parallel = dict(calls=ask("navigation")["calls"]+ask("delta")["calls"],parallel=True)
        with self.cp("navigation","delta",parallel_safe=["navigation","delta"]) as cp:
            r = self.run_steps(cp, parallel, LOOK, ask("navigation",mode="evidence"),
                              ask("navigation",mode="graph",frame_id=root),
                              ask("navigation",mode="wave"), ask("navigation",mode="change"),
                              ask("navigation",mode="triggers"),dict(disclose=dict(images=[REF])),
                              limits=Limits(context_images=1,context_bytes=1<<20))
            self.assertEqual(r["decisions"][0]["execution"],"parallel")
            self.assertEqual(cp.stats()["mcp"]["originals"],1)
            self.assertEqual(r["budgets"]["context"]["images"],1)
            proof, = r["view"]["history"][0]["receipts"]
            self.assertEqual(proof["semantic_support"],"requires_independent_review")
            self.assertNotIn(str(self.root),json.dumps(r["view"]))

    @unittest.skipUnless(EW, "supply Q5_EW")
    def test_full_dacf_fine_and_evolution(self):
        video = moving(self.root/"moving.mkv")
        with self.cp("full","dacf","relations","fine",path=video,observer=False,ew_root=EW) as cp:
            r = self.run_steps(cp,ask("full",2),ask("dacf"),ask("relations"),
                 ask("relations",channel="R1"), ask("relations",channel="spatial"),
                 ask("fine",bounds_pts=[0,1000],roi=[0,0,160,120]),ask("fine",bounds_pts=[200,400]))
            rows = [h["result"] for h in r["view"]["history"]]
            self.assertEqual(rows[0]["dimensions"],["D1","D2","D3","D4","D5","D6"])
            self.assertEqual(len(rows[0]["candidates"]),2)
            self.assertEqual(len(json.loads(cp.artifact("c1","receipt.json"))["measurements"]),17)
            self.assertTrue(rows[1]["plan"]["advisory_only"])
            self.assertTrue(rows[2]["records"] and rows[3]["records"] and rows[4]["records"])
            for rec in rows[2]["records"]:
                self.assertGreaterEqual(len(rec["roots"]),2)
                self.assertGreaterEqual(min(rec["shared_point_counts"]),2)
            with self.assertRaises(ValueError):
                cp.artifact("c1","routes.json")
            self.assertEqual(json.loads(cp.artifact("c3","routes.json"))["source_sha256"],source_digest(video))
            self.assertNotIn(str(self.root),json.dumps(r["view"]))
            self.assertEqual(rows[5]["receipt"]["coverage"]["ranking_scope"],"roi_local")
            self.assertFalse(rows[5]["receipt"]["coverage"]["parity_with_global_filtered"])
            self.assertEqual(len(rows[5]["receipt"]["coverage"]["support_pts"]),17)
            self.assertEqual(rows[6]["receipt"]["coverage"]["output_pts"],[200,400])
            m=cp.stats()["extensions"]
            self.assertEqual((m["full_builds"],m["relation_frames"],m["dacf_edges"]),(1,17,16))
            self.assertEqual(m["relation_hits"],2)
        with self.assertRaises(ValueError):
            cp.artifact("c1","receipt.json")

    @unittest.skipUnless(EW, "supply Q5_EW")
    def test_never_replace_full_with_sparse(self):
        with self.cp("full",ew_root=EW,observer=False) as cp:
            r=cp.run("Inspect",trace([ask("full",1),STOP]),limits=Limits(samples=1))
            self.assertEqual(r["reason"],"invalid_discovery_reservation")
            self.assertFalse(cp.stats()["extensions"])

    @unittest.skipUnless(PL, "supply Q5_PL")
    def test_prediloom_conditional_is_not_a_definite_hit(self):
        with self.cp("retrieve","prediloom","delta",observer=False,pl_root=PL) as cp:
            r=self.run_steps(cp,ask("retrieve",questions=[dict(terms=["local_point_pairs"],answer="yes")]),
                             ask("prediloom",goals=["change"]))
            result,plan=(h["result"] for h in r["view"]["history"])
            self.assertIn("R0-like local descriptor pairs",result["possible"])
            self.assertNotIn("R0-like local descriptor pairs",result["matches"])
            self.assertEqual(plan["plan"],["delta"])
            self.assertEqual(cp.stats()["adapters"]["decoder_starts"],0)

    def test_incremental_plan_then_exact_points(self):
        with self.cp("grid","delta",observer=False) as cp:
            def provider(v):
                if not v["history"]:
                    return ask("grid",8,method="incremental",levels=[4,8])
                if len(v["history"])==1:
                    if "result" not in v["history"][0]:
                        return dict(disclose=dict(details=["c1"]))
                    first,last=v["history"][0]["result"]["supports"]
                    self.assertTrue(all(x in last for x in first))
                    return ask("delta",points=[i for i,p in last])
                return STOP
            r=cp.run("Inspect",provider)
            self.assertEqual(r["reason"],STOP["reason"])
            a,b=(h["result"] for h in r["view"]["history"])
            self.assertEqual([i for i,p in a["supports"][-1]], b["support"])
            self.assertEqual(cp.stats()["adapters"]["probes"],1)

    def test_scope_and_disclosure_revocation(self):
        active=True
        with self.cp("delta",authorize=lambda _:active) as cp:
            def provider(view):
                nonlocal active
                if not view["history"]:
                    return ask("delta")
                active=False
                return dict(disclose=dict(details=["c1"]))
            r=cp.run("Inspect",provider)
            self.assertEqual((r["status"],r["view"],r["disclosures"]),("BLOCKED",None,[]))

    def test_grant_mutation_and_reentry(self):
        with self.assertRaises(ValueError):
            with Checkpoint(self.video,dict(task_id="q6",scope="full",source="0"*64),
                            allowed_root=self.root,enable=["delta"]):
                self.fail("accepted wrong digest")
        with self.cp("delta") as cp:
            self.assertEqual(cp.run("Inspect",None)["status"],"BLOCKED")
            with self.assertRaises(ValueError):
                cp.run("Inspect",trace([STOP]))

    def test_replacement_is_local_and_does_not_delete_native_candidate(self):
        # A contract-only negative control; the independent peer is a real locator.
        def decline(r):
            return dict(status="FOUND_NOT_SELECTED",candidates=[],excluded=["8"],local_reason="declined")
        with self.cp("delta","grid",observer=False,
                     replacements=dict(grid=(decline,dict(samples=0,features=0),"decline"))) as cp:
            r=self.run_steps(cp,ask("grid"),ask("delta",11,grid=12))
            self.assertIn("8",r["view"]["history"][1]["eligible"])
            self.assertEqual(r["view"]["history"][0]["result"]["excluded"],["8"])

    def test_native_route_measurements_and_originals(self):
        commands=[dict(kind="routes"),dict(kind="figure",pts=0),dict(kind="appearance",pts=0),
                  dict(kind="compare",pts_a=0,pts_b=600),dict(kind="triggers"),
                  dict(kind="recheck",trigger_step=4,item=0,start=0,end=1,fps=5,page_size=2),
                  dict(kind="resample",start=0,end=1,count=2),dict(kind="semantic",query="a pattern")]
        with self.cp("navigation") as cp:
            with self.assertRaises(ValueError):
                cp.native(commands,limits=Limits(observations=7))
            self.assertEqual(cp.stats()["mcp"]["opens"],0)
        with self.cp("navigation") as cp:
            r=cp.native(commands)
            rows=[s["result"] for s in r["steps"]]
            self.assertTrue(rows[0]["items"])
            self.assertTrue(all(item["status"]=="completed" for item in rows[1:6]))
            self.assertEqual(rows[4]["items"][0]["trigger_id"],rows[5]["trigger_id"])
            self.assertEqual([p["ordinal"] for p in rows[6]["originals"]],[0,5])
            self.assertEqual(rows[7]["status"],"dependency_missing")
            self.assertEqual((r["originals"],r["observation_reservation"],r["context_disclosures"]),(2,8,0))

    def test_unsafe_parallel_disabled(self):
        with self.assertRaises(ValueError):
            self.cp("full",parallel_safe=["full"])

    @unittest.skipUnless(EW and PL, "supply Q5_EW and Q5_PL")
    def test_rc5_refuses_one_address_as_a_group(self):
        with self.cp(ew_root=EW,pl_root=PL,authorize=lambda req:req.get("ordinal")!=3) as cp:
            with self.assertRaises(ValueError):
                cp.batch([(1,200),(3,600)],time_base="1/1000")
            self.assertEqual(cp.stats()["subtitle"],{})

    @unittest.skipUnless(EW and PL, "supply Q5_EW and Q5_PL")
    def test_separate_rc5_batch_and_reference_pixels(self):
        srt=self.root/"input.srt"
        srt.write_text("1\n00:00:00,100 --> 00:00:00,650\nMoon\n\n2\n00:00:00,700 --> 00:00:01,200\nPause\n")
        source=self.root/"text.mkv"
        subprocess.run(["ffmpeg","-v","error","-i",self.video,"-i",srt,"-map","0:v:0","-map","1:s:0",
                       "-c:v","copy","-c:s","srt","-fflags","+bitexact",source], check=True)
        rgb=subprocess.check_output(["ffmpeg","-v","error","-i",source,"-map","0:v:0","-fps_mode","passthrough",
                                     "-pix_fmt","rgb24","-f","rawvideo","-"])
        queries=[dict(query=q,start=0,end=2,cursor=0,page_size=2,channel="subtitle")
                 for q in ("moon","pause","moon")]
        with self.cp("subtitle",path=source,ew_root=EW,pl_root=PL) as cp:
            result=cp.batch([(i,200*i) for i in (1,3,5,7)],time_base="1/1000",queries=queries)
            self.assertEqual((result["context_disclosures"],result["observation_attempts"]),(0,4))
            self.assertEqual(cp.stats()["mcp"]["opens"],0)
            m=cp.stats()["subtitle"]
            self.assertEqual((m["track_refs"],m["statistics"]["extract"],m["audioprobes"]),(3,1,0))
            self.assertEqual(m["statistics"]["decoders"],2)
            stride=128*96*3
            for i,rec in zip((1,3,5,7),result["originals"],strict=True):
                self.assertEqual(rec["sha256_rgb"],sha256(rgb[i*stride:(i+1)*stride]).hexdigest())

    @unittest.skipUnless(WEIGHTS and AKS,"supply Q5_WEIGHTS and Q5_AKS")
    def test_single_model_distinct_outputs(self):
        texts=["a colorful pattern","a moving object"]
        with self.cp("qcsf","events","aks",observer=False,weights=WEIGHTS,aks_root=AKS) as cp:
            r=self.run_steps(cp,*(ask(name,grid=8,texts=texts) for name in ("qcsf","events","aks")))
            a=cp.stats()["adapters"]
            self.assertEqual((a["model_loads"],a["image_encodings"],a["feature_hits"],a["selector_starts"]),
                             (1,8,16,1))
            self.assertEqual(len(r["view"]["history"]),3)
            self.assertEqual(r["budgets"]["observation"]["attempts"],0)

    @unittest.skipUnless(RUST, "supply Q5_RUST executable")
    def test_optional_kernel_equivalence_and_pin(self):
        rows=[(7,2,1,1,3,2,2,4,4,0,0,9,0,-1,-2,-3)]
        queries=[(7,2,1,1,3,2,3,4,4,4,4,1,2,3,1)]
        expected=kernel(rows,queries)
        self.assertEqual(expected,kernel(rows,queries,binary=RUST,binary_sha256=source_digest(Path(RUST))))
        with self.assertRaises(ValueError):
            kernel(rows,queries,binary=RUST,binary_sha256="0"*64)


if __name__=="__main__":
    unittest.main()
