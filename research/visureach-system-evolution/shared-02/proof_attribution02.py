"""Native clock-role attribution. Not part of official D0/D1 timing rows."""
from argparse import ArgumentParser
from pathlib import Path
from bench02 import out,worker
from controls02 import exact_clock_legs
from bench import MEDIA,PINS
from run import stats,delta
from seek import route

if __name__=='__main__':
    p=ArgumentParser();p.add_argument('media',type=Path);p.add_argument('case',choices=MEDIA)
    p.add_argument('profile',choices=('D0','D1'));p.add_argument('--plan-only',action='store_true')
    a=p.parse_args();a.no_proof=a.no_screen=a.alt=False;a.rounds=1
    q=[]
    if a.plan_only:
        assert a.profile=='D0'
        name=MEDIA[a.case];src=(a.media/(name+'.mp4')).resolve(strict=True)
        g=dict(task_id='shared-02-native-plan-attribution',source=PINS[name],scope='whole:stream0:v1')
        with exact_clock_legs(q),route.LazyCheckpoint(src,g,allowed_root=src.parent,enable=['grid'],
                   addresses=[60,72],lazy=True,share=False,observer=False,
                   authorize=lambda r:all(r.get(k)==v for k,v in g.items())) as c:
            t=stats();v=c.plan(dict(g,limit=2,query='{"method":"predeclared"}'))
            assert v['planned_only'] and v['status']=='UNKNOWN' and len(v['candidates'])==2
            out(kind='legacy_plan_probe_leg',case=a.case,profile=a.profile,cost=delta(t),stages=q,
                metrics=c.plan.metrics,scope='Stage only. Not a complete evidence request.')
    else:
        with exact_clock_legs(q):worker(a,a.profile)
        verify=[r for r in q if r['kind']=='complete_clock']
        planned=[r for r in q if r['kind']=='prior_proof_plan']
        assert len(verify)==(2 if a.profile=='D0' else 1)
        assert len(planned)==(1 if a.profile=='D0' else 0)
        out(kind='clock_roles',profile=a.profile,stages=q,note='Nested direct instruments, not timings to sum.')
