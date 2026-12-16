"""Controls for authorization, lazy loading and repeatability. No model needed for static checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from trial import Pool, ScopedCheckpoint, Limits, prepare, compare, ARMS, spec
from host import trace

class Controls(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)
        self.file,meta=prepare("short",self.path)
        self.grant=dict(task_id="control",scope="whole-stream0",source=meta["source"])
        self.pool=Pool(self.path,resident=True)

    def create(self, **kw):
        return ScopedCheckpoint(self.file,self.grant,allowed_root=self.path,weights=self.path,
                    enable=["delta","qcsf"],observer=False,pool=self.pool,**kw)

    def test_disabled_and_no_semantic_use(self):
        with self.create() as c:
            r=c.run("no semantic",trace([dict(calls=[spec("delta",0)],parallel=False),
                                        dict(stop="UNKNOWN",reason="measurement only")]))
        self.assertEqual(r["metrics"]["calls"],1)
        self.assertIsNone(self.pool.bundle)
        self.assertFalse(c.timers)

    def test_denied(self):
        with self.assertRaises(ValueError):
            with self.create(authorize=lambda _:False):
                self.fail("unauthorized")
        self.assertIsNone(self.pool.bundle)

    def test_feature_budget(self):
        with self.create() as c:
            r=c.run("insufficient",trace([dict(calls=[spec("qcsf",0)],parallel=False)]),
                    limits=Limits(features=1))
        self.assertEqual(r["status"],"UNKNOWN")
        self.assertFalse(c.timers)

    def test_busy_and_closed(self):
        with self.create():
            with self.assertRaises(ValueError):
                with self.create():
                    self.fail("concurrent lease")
            with self.assertRaises(ValueError):
                self.pool.close()
        self.pool.close()
        with self.assertRaises(ValueError):
            with self.create():
                self.fail("closed")

    def test_bad_weights(self):
        with self.create() as c:
            r=c.run("bad asset root",trace([dict(calls=[spec("qcsf",0)],parallel=False),
                                              dict(stop="UNKNOWN",reason="cannot infer")]))
        self.assertEqual(r["status"],"UNKNOWN")
        self.assertTrue(c.timers["inclusive_bind_ns"]>0)
        self.assertIsNone(self.pool.bundle)
        self.assertFalse(c.timers["loads"])

    def test_source_revision(self):
        self.file.write_bytes(b"new")
        with self.assertRaises(ValueError):
            with self.create():
                self.fail("bad source")
        self.assertIsNone(self.pool.bundle)


def recount():
    data=json.loads(Path(__file__).with_name("results.json").read_bytes())
    rows=data["rows"]
    assert [r["arm"] for r in rows]==ARMS+ARMS[::-1]
    assert compare(rows)
    for row in rows:
        for t,src in zip(row["tasks"],data["sources"],strict=True):
            m=t["adapter"]
            assert t["proof"]["source"]==src["source"] and t["proof"]["sha256_rgb"]==src["first_sha256_rgb"]
            assert m["probes"]==1 and m["image_encodings"]==m["decoded_frames"]==m["feature_hits"]==16
            assert m["text_encodings"]==2 and m["field_pairs"]==64 and t["mcp"]["originals"]==1
            assert m["rgb_bytes"]==m["feature_bytes"]==m["text_bytes"]==0
        c=row["cost"]
        print(row["repeat"],row["arm"],round(c["wall_ns"]/1e9,3),round(c["cpu_ns"]/1e9,3),
              round(c["tree_rss_peak_bytes"]/2**20,2),
              [(round(t["wall_ns"]/1e9,3),round(t["idle_rss"]/2**20,2)) for t in row["tasks"]])


if __name__=="__main__":
    recount()
    unittest.main()
