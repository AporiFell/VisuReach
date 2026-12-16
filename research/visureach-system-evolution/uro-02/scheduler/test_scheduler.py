"""Unit controls for independent resource admission plus a live optional cancellation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from admission import FIFO, Job, relation_payload, MIB


class Controls(unittest.TestCase):
    def test_nonuniform_window(self):
        self.assertEqual(relation_payload(320,180,[.1,.8,29.99,30,60]),320*180*(4*5+12*3))
        for rows in [[],[.1,.1],[0,float("nan")]]:
            with self.assertRaises(ValueError):
                relation_payload(320,180,rows)

    def test_unfit_never_shrinks(self):
        q = FIFO(2,704*MIB)
        charge = relation_payload(1920,1080,(i/30 for i in range(108000)))
        self.assertEqual(charge,25_505_280_000)
        self.assertEqual(q.enqueue(Job("hour",charge)),"REFUSED")
        self.assertIsNone(q.admit())
        self.assertEqual(q.reserved,0)

    def test_fifo_prevents_bypass(self):
        q = FIFO(2,7)
        for task,cost in [("a",5), ("b",5), ("c",1)]:
            q.enqueue(Job(task,cost))
        self.assertEqual(q.admit().task,"a")
        self.assertIsNone(q.admit())
        self.assertEqual(q.cancel("b"),"CANCELLED")
        self.assertEqual(q.admit().task,"c")
        self.assertEqual(q.peak,6)

    def test_drain_then_retry(self):
        q = FIFO(2,10)
        for task in ["first","second","retry"]:
            q.enqueue(Job(task,10))
        q.admit()
        self.assertEqual(q.cancel("first"),"DRAINING")
        self.assertIsNone(q.admit())
        self.assertEqual(q.reserved,10)
        self.assertEqual(q.reaped("first",success=True),"CANCELLED")
        self.assertEqual(q.admit().task,"second")
        self.assertEqual(q.reaped("second",success=False),"FAILED")
        self.assertEqual(q.admit().task,"retry")
        self.assertEqual(q.reaped("retry",success=True),"COMPLETED")
        self.assertFalse(q.live)
        self.assertEqual(q.reserved,0)
        with self.assertRaises(ValueError):
            q.reaped("retry",success=True)

    def test_invalid_credit(self):
        q=FIFO(1,10)
        for n in [False,-1,0,1.1,None]:
            with self.assertRaises(ValueError):
                q.enqueue(Job("A",n))
        q.enqueue(Job("A",9))
        with self.assertRaises(ValueError):
            q.enqueue(Job("A",1))


def live():
    from bench import batch, fixture, require
    with TemporaryDirectory() as d:
        r=batch(fixture(Path(d)),"bounded",cancel_active="heavy1")
    jobs=r["jobs"]
    require(jobs["heavy1"]["state"]=="CANCELLED" and "check" not in jobs["heavy1"],"cancel")
    require(r["events"][1]==["heavy1","CANCELLED",0],"early reservation release")
    require(jobs["heavy2"]["check"]["evolution"]==28 and jobs["light"]["originals"]==1,
            "capacity did not recover")
    print(json.dumps(r,indent=2))


if __name__=="__main__":
    import sys
    if "--live" in sys.argv:
        live()
    else:
        unittest.main()
