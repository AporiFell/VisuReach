import os
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import numpy as np
import cv2
from worker import bind
from admission import select,Budget,M
from demand import Query,resolve
from stages import spatial_fn
from windows import Results,ordered
from experiment import PairLK

class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bind()

    def test_direction_family_order_and_ownership(self):
        a,b=[np.zeros((48,48),np.uint8) for _ in range(2)]
        p=np.array([[[8.,9.]],[[10.,12.]]],np.float32)
        fn=PairLK(Counter())
        def go(x=a,y=b,points=p,w=15):
            return fn.calcOpticalFlowPyrLK(x,y,points,None,winSize=(w,w),maxLevel=2)
        with patch.object(cv2,'calcOpticalFlowPyrLK',return_value=object()) as native:
            go()
            fn.record=False
            go(points=p.copy())
            self.assertEqual(native.call_count,1)
            go(b,a)
            go(points=p[::-1].copy())
            go(points=p[:1])
            go(w=13)
            go(a.copy(),b)
            self.assertEqual(native.call_count,6)

    def test_abstentions_and_time_gate(self):
        from evidenweft_runtime import spatial
        from if16_research import nominate
        frames=[dict(source_frame=i,pts=round(t*10),t=t,time_base='1/10',sharpness=q,
                     gray=np.zeros((16,16),np.uint8),rgb=np.zeros((16,16,3),np.uint8))
                for i,(t,q) in enumerate([(0,0),(0.1,10),(0.2,12),(20,12)])]
        with patch.object(nominate,'register',return_value=None):
            sets=[]
            for m in ('native','thin'):
                _,trace=spatial_fn(spatial.paired_endpoints,m)(frames,{'sha256':'a'*64},measure=lambda *a:self.fail())
                sets.append({tuple(x['pts']) for x in trace})
            self.assertEqual(*sets)
            self.assertIn((0,1),sets[0])
            self.assertIn((1,2),sets[0])
            self.assertTrue(all(b<20 for a,b in sets[0]))

    def test_admission(self):
        clock=[dict(frame=i,pts=i*1000,seconds=i) for i in range(80)]
        b=Budget(2,4096*M,8192*M)
        def decide(b,**kw):
            return select(320,192,clock,b,reviewed=True,**kw)['mode']
        self.assertEqual(decide(b),'A')
        self.assertEqual(decide(b,allow_two=True),'two A')
        self.assertEqual(decide(replace(b,cpus=1),allow_two=True),'A')
        self.assertEqual(decide(replace(b,state_cap=M)),'joint')
        self.assertEqual(decide(replace(b,concurrent=4)),'BLOCKED')
        self.assertEqual(decide(replace(b,available=M)),'BLOCKED')
        self.assertEqual(decide(replace(b,rgb_cap=1)),'BLOCKED')
        self.assertEqual(select(320,192,clock,b)['mode'],'BLOCKED')
        clock[1]['pts']=0
        self.assertEqual(decide(b),'BLOCKED')

    def test_full_history(self):
        calls=[]
        def execute(**kw):
            calls.append(kw)
            return dict(evolution={'R4':dict(chains=[dict(pts=[1,5,10])],extended=[])})
        src=dict(sha256='x',time_base='1/1')
        q=Query('x',0,'1/1',4,6,'E')
        rows,_=resolve(q,src,[],execute)
        self.assertEqual(calls,[{}])
        self.assertEqual(len(rows),1)
        with self.assertRaises(ValueError):
            resolve(replace(q,stream=1),src,[],execute)

    def test_result_bound(self):
        q=Results(2,256)
        with self.assertRaises(MemoryError):
            q.run(lambda: bytes(200))
        self.assertEqual(q.stats['active'],0)
        self.assertEqual(q.stats['ready'],0)

    def test_trial_gate(self):
        from trials import require_short,verify
        import json
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/'wrong.mp4'
            self.assertEqual(verify(src,'298'),'missing')
            src.write_bytes(b'wrong')
            self.assertEqual(verify(src,'298'),'wrong_sha256')
            (root/'298-baseline').mkdir()
            (root/'298-baseline/rows.jsonl').write_text(json.dumps(dict(recipe='A')))
            with self.assertRaises(ValueError):
                require_short(root)

    def test_guard(self):
        import d1_fast, resumable
        with self.assertRaises(ValueError):
            d1_fast.verify(resumable.scan,'0'*64)

    def test_abort_and_reap(self):
        import measurements, evidenweft_runtime as ew
        import threading
        if not os.environ.get('U7_CONTROL'):
            self.skipTest('requires private control')
        with tempfile.TemporaryDirectory() as tmp, ordered(2,result_limit=256) as stats:
            with self.assertRaises(MemoryError):
                ew.index_full_source(os.environ['U7_CONTROL'],tmp,runtime_root=measurements.tree())
            self.assertEqual(stats['results']['active'],0)
            self.assertEqual(stats['results']['joined'],1)
            self.assertGreaterEqual(stats['results']['cancel_requests'],1)
            self.assertFalse(any(t.name.startswith('ThreadPoolExecutor') for t in threading.enumerate()))
            self.assertFalse((Path(tmp)/'manifest.json').exists())


if __name__=='__main__':
    unittest.main()
