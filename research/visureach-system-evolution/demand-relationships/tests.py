from dataclasses import replace
import json
import os
from pathlib import Path
import unittest

from closure import bind, Grant, Query, Target, Task, graph, join, project, wire


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bind()
        from evidenweft_runtime import relations
        cls.rel=relations
        cls.src=Path(os.environ['P'])/'control.mkv'
        cls.meta,cls.clock=relations.probe_source(cls.src)
        cls.g=Grant('local',cls.meta['sha256'],1)
        cls.q=Query(cls.g.source,0,cls.meta['time_base'],901,902,'R0')
        cls.t=Target(cls.q)

    def task(self,**kw):
        return Task(self.src,self.meta,self.clock,self.g,
                    lambda:dict(evolution={},comparisons=[]),**kw)

    def test_status(self):
        a=self.task()
        for t in [replace(self.t,scope='unbound-person'),replace(self.t,observations=('original',))]:
            rows,info=a.evaluate(t,self.g)
            self.assertIsNone(rows)
            self.assertEqual(info['status'],'UNKNOWN')
        self.assertFalse(a.state)
        for lo,hi in [(-1,0),(5,4),(0,self.clock[-1]['pts']+1),(False,0)]:
            with self.assertRaises(ValueError):
                a.evaluate(Target(replace(self.q,start_pts=lo,end_pts=hi)),self.g)
        rows,info=a.evaluate(Target(replace(self.q,start_pts=9000,end_pts=9100)),self.g)
        self.assertEqual((rows,info['status'],info['outside'],info['evidence']),
                         ([], 'NOT_FOUND','NOT_COMPUTED','NOT_OBSERVED'))

    def test_history_and_competitors(self):
        from test_lifecycle import witness
        # Success at PTS 4 suppresses a visible success at PTS 5.
        clock=[dict(pts=i,seconds=i) for i in range(6)]
        q=replace(self.q,channel='E',start_pts=5,end_pts=5)
        keys=[(1,2),(2,3),(3,4),(3,5)]
        roots,competition,_=graph(clock,{k:['near'] for k in keys},q)
        self.assertEqual(roots,set(keys))
        self.assertEqual(competition,set(keys[2:]))
        obs=[witness(i,j,state,k) for k,((i,j),state) in enumerate(zip(keys,
             ['approaching','separating','approaching','direction_changed']))]
        def view(rows):
            doc=dict(evolution=join(self.rel,[dict(R3=[r],R4=[]) for r in rows]))
            return [x[2]['keys'] for x in project(doc,q) if x[1]=='extended']
        self.assertEqual(view(obs),[])
        self.assertEqual(view(obs[:2]+obs[3:]),[[0,1,3]])
        self.assertEqual(view(obs[:2]+obs[2:][::-1]),[[0,1,3]])

    def test_actual_plan_all_gaps(self):
        from test_lifecycle import witness
        # Exhaust every inter-frame cut with eligible and ineligible roots.
        modes={}
        for mode,edges in self.rel.comparison_plan(self.clock).items():
            if mode in ('near','long'):
                for e in edges:
                    modes.setdefault(e,[]).append(mode)
        rows={}
        for k,(i,j) in enumerate(sorted(modes)):
            obs=witness(self.clock[i]['pts'],self.clock[j]['pts'],
                        ['approaching','separating','comotion'][k%3],k,k%7!=0)
            obs['indices']=[i,j]
            rows[i,j]=dict(R3=[obs],R4=[])
        full=dict(evolution=join(self.rel,rows.values()))
        for f in self.clock[:-1]:
            t=f['pts']+1
            q=replace(self.q,channel='E',start_pts=t,end_pts=t)
            roots,_,reason=graph(self.clock,modes,q)
            self.assertIsNone(reason)
            sub=dict(evolution=join(self.rel,[rows[e] for e in sorted(roots)]))
            self.assertEqual(wire(project(full,q)),wire(project(sub,q)))

    def test_planner_fallback(self):
        a=self.task()
        a.modes[16,17]=['near']
        called=[]
        def full():
            called.append(True)
            return dict(evolution={})
        a.full=full
        _,result=a.evaluate(Target(replace(self.q,channel='E')),self.g)
        self.assertEqual(result['status'],'FULL_FALLBACK')
        self.assertEqual(called,[True])

    def test_invalidate(self):
        for target,grant in [
            (self.t,replace(self.g,task='other')),(self.t,replace(self.g,authorized=False)),
            (self.t,replace(self.g,epoch=2)),(replace(self.t,recipe='near'),self.g),
            (replace(self.t,revision='other'),self.g),
            (Target(replace(self.q,stream=1)),self.g),
            (Target(replace(self.q,time_base='1/2')),self.g),
            (Target(replace(self.q,source_sha256='x')),self.g)]:
            a=self.task()
            a.evaluate(self.t,self.g)
            self.assertTrue(a.state)
            with self.assertRaises(ValueError):
                a.evaluate(target,grant)
            self.assertTrue(a.closed)
            self.assertFalse(a.state)

    def test_interrupt_and_restart(self):
        a=self.task()
        first,_=a.evaluate(self.t,self.g)
        count=iter([False,False,True])
        with self.assertRaises(InterruptedError):
            a.evaluate(Target(replace(self.q,channel='E')),self.g,interrupt=lambda:next(count))
        self.assertFalse(a.state)
        with self.assertRaises(InterruptedError):
            a.evaluate(self.t,self.g)
        again,info=self.task().evaluate(self.t,self.g)
        self.assertEqual(again,first)
        self.assertEqual(info['reused'],0)

    def test_budget_and_integrity(self):
        a=self.task(limit=1)
        with self.assertRaises(MemoryError):
            a.evaluate(self.t,self.g)
        self.assertFalse(a.state)
        a=self.task()
        a.evaluate(self.t,self.g)
        key=next(iter(a.state))
        raw,h,n=a.state[key]
        a.state[key]=(raw+b' ',h,n)
        with self.assertRaises(ValueError):
            a.evaluate(self.t,self.g)
        self.assertTrue(a.closed)


if __name__=='__main__':
    unittest.main()
