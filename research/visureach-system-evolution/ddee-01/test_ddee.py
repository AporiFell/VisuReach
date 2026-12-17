from dataclasses import replace
from pathlib import Path
import random
import unittest
from types import SimpleNamespace

from planner import Plan
from closure import graph

class PlanTests(unittest.TestCase):
    def test_native_root_differential_multiple_clocks(self):
        rng=random.Random(28741)
        n=0
        for increments in ([40],[83],[33,41,25,66],[101,30,75,299,30]):
            for start in (0,28430,59901):
                pts=[start]
                for j in range(0,95):
                    pts.append(pts[-1]+increments[j%len(increments)])
                clock=[dict(pts=p,seconds=p/1000) for p in pts]
                modes={(i,j):[rng.choice(("near","long","5fps"))]
                       for i,p in enumerate(pts) for j in range(i+1,min(i+6,len(pts)))
                       if p//30000==pts[j]//30000 and rng.randrange(4)}
                p=Plan(clock,modes,"1/1000")
                for j in range(len(pts)-1):
                    for lo,hi in [(pts[j],pts[j]),(pts[j]+1,pts[j+1]-1),
                                  (pts[j],pts[min(j+6,95)]),(pts[0],pts[j])]:
                        for k in ("E","R0","R1","R3","R4"):
                            q=SimpleNamespace(start_pts=lo,end_pts=hi,channel=k)
                            self.assertEqual(graph(clock,modes,q),p.roots(q))
                            n+=1
        self.assertEqual(n,22800)

    def test_suppression_keeps_invisible_earlier_success(self):
        clock=[dict(pts=i,seconds=i) for i in range(6)]
        keys=[(1,2),(2,3),(3,4),(3,5)]
        x=Plan(clock,{k:["near"] for k in keys},"1/1")
        q=SimpleNamespace(start_pts=5,end_pts=5,channel="E")
        self.assertEqual(x.roots(q),(set(keys),set(keys[2:]),None))

    def test_refuse_unproven_boundaries(self):
        clock=[dict(pts=29999,seconds=29.999),dict(pts=30001,seconds=30.001)]
        x=Plan(clock,{(0,1):["near"]},"1/1000")
        q=SimpleNamespace(start_pts=29999,end_pts=30001,channel="E")
        self.assertEqual(x.roots(q)[2],"unproven planner boundary")
        clock[0]["seconds"]=30.
        x=Plan(clock,{(0,1):["near"]},"1/1000")
        self.assertEqual(x.roots(q)[2],"clock window disagreement")

if __name__=="__main__":
    unittest.main()
