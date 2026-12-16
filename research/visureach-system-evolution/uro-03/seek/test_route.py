"""Functional controls outside the timed benchmark; actual stdio and image verification."""
import json
from pathlib import Path
import tempfile
import subprocess
import unittest

from route import LazyCheckpoint, Checkpoint, source_digest
from checkpoint import Limits, trace
from test_checkpoint import ask, STOP, LOOK, REF
from bench import generate


class Controls(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.src = generate(self.root)
        self.grant = dict(task_id="uro-controls", scope="whole:stream0:v1", source=source_digest(self.src))
        self.candidate = dict(pts=500, ordinal=5, id="5")

    def open(self, cls=LazyCheckpoint, **kwargs):
        return cls(self.src, self.grant, allowed_root=self.root, enable=["navigation","grid"], **kwargs)

    def test_cold_claim_survives_promotion(self):
        # White-box: independently ask the real verifier again about the first receipt.
        with self.open() as cp:
            origin, = cp.live.verify(self.grant,self.candidate)
            first_png = cp.live.image(origin)
            self.assertIsNone(cp.live.attest[0]["in_catalog"])
            with self.assertRaises(ValueError):
                cp.live._tool("catalog_search",mode="overview")
            cp.live.overview(dict(self.grant,limit=4))
            cp.live.overview(dict(self.grant,limit=4))
            block, = cp.live._tool("claim_verify",evidence_ids=[origin["reference"]])
            proof = json.loads(block["text"])
            self.assertEqual(proof["source_integrity"],"verified")
            self.assertEqual(proof["items"][0]["evidence_id"],origin["reference"])
            self.assertEqual(proof["items"][0]["redecoded_sha256"],cp.live.attest[0]["png_sha256"])
            self.assertEqual(cp.live.image(origin),first_png)
            self.assertEqual(cp.live.stats()["promotions"],1)
        self.assertEqual(cp.live.stats()["index_starts"],1)
        with self.assertRaises(ValueError):
            cp.live.image(origin)

    def test_disclosure_after_revocation(self):
        allowed = True
        def decide(view):
            nonlocal allowed
            if not view["history"]:
                return ask("grid",5,method="equal",levels=[5])
            if not view["history"][0]["observed"]:
                return LOOK
            allowed = False
            return dict(disclose=dict(images=[REF]))
        with self.open(authorize=lambda req:allowed) as cp:
            r = cp.run("Review primary evidence",decide,limits=Limits(context_images=1))
            self.assertTrue(cp.revoked)
            self.assertEqual(r["budgets"]["context"]["images"],0)
            self.assertEqual(cp.live.stats()["originals"],1)
            with self.assertRaises(ValueError):
                cp.live.overview(dict(self.grant,limit=1))
        self.assertEqual(cp.live.stats()["index_starts"],0)

    def test_revision_and_task(self):
        with self.open() as cp:
            row, = cp.live.verify(self.grant, self.candidate)
            with self.assertRaises(ValueError):
                cp.live.image(row | dict(task_id="other"))
            with self.src.open("ab") as f:
                f.write(b"revision")
            with self.assertRaises(ValueError):
                cp.live.image(row)
            with self.assertRaises(ValueError):
                cp.live.overview(dict(self.grant,limit=1))
        self.assertEqual(cp.live.stats()["index_starts"],0)

    def test_invalid_pts(self):
        with self.open() as cp:
            with self.assertRaises(ValueError):
                cp.live.verify(self.grant,self.candidate | {"pts":501})
            self.assertEqual(cp.live.stats()["originals"],0)
            self.assertFalse(cp.live.attest)

    def test_no_observation_budget(self):
        with self.open() as cp:
            r = cp.run("Inspect",trace([ask("grid",5,method="equal",levels=[5]),LOOK,STOP]),
                       limits=Limits(observations=0))
            self.assertEqual(r["reason"],"observation_budget_refused")
            self.assertEqual(cp.live.stats()["opens"],0)

    def test_corrupt_transfer_closed(self):
        with self.open(addresses=[0],share=True) as cp:
            original=cp.plan.transfer
            def damage(folder,req):
                pin=original(folder,req)
                with (folder/"exact-clock.json").open("ab") as f:
                    f.write(b" ")
                return pin
            cp.plan.transfer=damage
            r=cp.run("Inspect",trace([ask("grid",1,method="predeclared"),LOOK,STOP]),
                     limits=Limits(context_images=1))
            self.assertFalse(r["view"]["history"][0]["receipts"])
            self.assertEqual(cp.live.stats()["originals"],0)
            self.assertEqual(cp.plan.store.stats["hits"],1)
        self.assertEqual(cp.plan.store.payload,0)
        self.assertEqual(cp.plan.store.stats["releases"],1)

    def test_bypass_reprobes(self):
        values=[]
        for budget in (1,1<<20):
            with self.open(addresses=[0],share=True,cap=budget) as cp:
                r=cp.run("Inspect",trace([ask("grid",1,method="predeclared"),LOOK,STOP]))
                receipt,=r["view"]["history"][0]["receipts"]
                values.append((cp.live.image(receipt),receipt["pts"],receipt["time_base"]))
            events=cp.live.stats()["starts"]
            self.assertEqual(events.count("clock"),int(budget==1))
            self.assertEqual(events.count("imported_clock"),int(budget>1))
            self.assertEqual(cp.plan.store.payload,0)
        self.assertEqual(values[0],values[1])

    def test_transfer_revoked(self):
        allowed=True
        def authorize(req):
            return allowed
        def choose(view):
            nonlocal allowed
            if not view["history"]:
                return ask("grid",1,method="predeclared")
            allowed=False
            return LOOK
        with self.open(addresses=[0],share=True,authorize=authorize) as cp:
            cp.run("Inspect",choose)
            self.assertTrue(cp.revoked)
            self.assertEqual(cp.live.stats()["originals"],0)
            self.assertEqual(cp.plan.store.stats["hits"],0)
        self.assertEqual(cp.plan.store.payload,0)

    def test_wrong_ordinal_not_admitted(self):
        with self.open(addresses=[24],share=True) as cp:
            r=cp.run("Inspect",trace([ask("grid",1,method="predeclared"),STOP]))
            self.assertTrue(r["view"]["history"][0]["error"])
            self.assertIsNone(cp.plan.store)
            self.assertFalse(cp.live.stats()["opens"])

    def test_ambiguous_video_stream_rejected(self):
        second=self.root/"dual.mp4"
        subprocess.run(["ffmpeg","-v","error","-i",self.src,"-map","0:v:0","-map","0:v:0",
                        "-c","copy",second],check=True)
        self.src=second
        self.grant["source"]=source_digest(second)
        with self.open(addresses=[0],share=True) as cp:
            r=cp.run("Inspect",trace([ask("grid",1,method="predeclared"),STOP]))
            self.assertTrue(r["view"]["history"][0]["error"])
            self.assertIsNone(cp.plan.store)
            self.assertFalse(cp.live.stats()["opens"])

    def test_replaced_after_plan(self):
        def choose(view):
            if not view["history"]:
                return ask("grid",1,method="predeclared")
            with self.src.open("ab") as f:
                f.write(b"stale")
            return LOOK
        with self.open(addresses=[0],share=True) as cp:
            cp.run("Inspect",choose)
            self.assertTrue(cp.revoked)
            self.assertEqual(cp.live.stats()["originals"],0)
            self.assertEqual(cp.plan.store.stats["hits"],0)
        self.assertEqual(cp.plan.store.payload,0)

    def test_partial_grant_and_disabled_reuse_refused(self):
        with self.assertRaises(ValueError):
            self.open(addresses=[0],share=True,reuse=False)
        self.grant["scope"]="partial:stream0:v1"
        with self.assertRaises(ValueError):
            self.open(addresses=[0],share=True)

    def test_identical_stock_reference(self):
        # Untouched Q6, including its original installed 0.6 launcher, versus lazy.
        values = []
        for cls in (Checkpoint,LazyCheckpoint):
            with self.open(cls) as cp:
                report=cp.run("Inspect",trace([ask("grid",5,method="equal",levels=[5]),LOOK,
                            ask("navigation",30),dict(disclose=dict(images=[REF])),STOP]),
                            limits=Limits(context_images=1))
                self.assertEqual(report["reason"],STOP["reason"])
                h1,h2=report["view"]["history"]
                r,=h1["receipts"]
                self.assertIsNone(h2["error"])
                values.append((h1["result"],h2["result"],{k:v for k,v in r.items() if k!="reference"},
                               cp.live.image(r)))
        self.assertEqual(values[0],values[1])


if __name__=="__main__":
    unittest.main()
