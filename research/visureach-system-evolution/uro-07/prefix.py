"""Equal-work native root diagnostic. Includes witness construction, stops before E join."""
from collections import Counter, defaultdict
from hashlib import sha256
import inspect
import json
from pathlib import Path
import sys
import time

from worker import bind


def evaluate(r,clock,source,pairs,frames,reuse):
    from local_observation import correspond,fit
    from experiment import PairLK,timed
    from lifecycle import construct,encode
    import paged
    if sha256(Path(r.__file__).read_bytes()).hexdigest()!=paged.REL:
        raise ValueError('wrong relation source')
    raw=inspect.getsource(r.compute_relations)
    body=raw[raw.index('    params = Parameters()'):raw.index('    for win, dirty in dirty_by_win.items():')]
    body=paged.change(body,'            items.append(item)','            seal(item,observations if witness_arms else {})')
    stats=Counter()
    seals=[]
    ranking=[]
    def ordered(candidates,**kw):
        at=time.perf_counter_ns()
        rows=sorted(candidates,**kw)
        stats['sort_ns']+=time.perf_counter_ns()-at
        ranking.append([(float(v).hex(),a['id'],b['id']) for v,a,b,*_ in rows])
        return rows
    def seal(item,witnesses):
        seals.append(sha256(encode([ranking,item,witnesses])).hexdigest())
        ranking.clear()
    class Access:
        def __getitem__(self,k):
            at=time.perf_counter_ns()
            v=frames[k]
            stats['access_ns']+=time.perf_counter_ns()-at
            stats['access_n']+=1
            return v
    points=[r.frame_id(source['sha256'],x['frame'],x['pts'],source['time_base']) for x in clock]
    grays=Access()
    ew=set(r.RELATION_OPTIONS)
    g=dict(vars(r),points=points,clock=clock,work_grays=grays,grays=grays,by_pair=pairs,
           guarded_box=None,active_cache_root=None,scoped=False,enabled_set=ew,
           evolution_arms=ew & {'R3','R4'},evolution_pairs={k for k,v in pairs.items()
           if set(v)&{'long','near'}},seal=seal,fit=fit,correspond=correspond)
    proxy=PairLK(stats)
    def wrap(name):
        f=g[name]
        if name=='relation_rows':
            f=construct(f,inspect.getsource(f),sorted=ordered)
        if reuse and name in ('source_tracks','fit_point_support'):
            f=construct(f,inspect.getsource(f),cv2=proxy)
        def call(*a,**kw):
            if name=='source_tracks':
                proxy.saved.clear()
                proxy.record=True
            elif name=='fit_point_support':
                proxy.record=False
            return f(*a,**kw)
        return timed(stats,name,call)
    for name in ('source_tracks','fit_point_support','witness_pair','relation_rows','describe_groups','reference_model'):
        g[name]=wrap(name)
    exec(compile('def run():\n'+body,'<pinned root loop>','exec'),g)
    t=time.perf_counter_ns()
    c=time.process_time_ns()
    g['run']()
    stats['cpu_ns']=time.process_time_ns()-c
    stats['wall_ns']=time.perf_counter_ns()-t
    if len(seals)!=len(pairs):
        raise ValueError('prefix support')
    return dict(reuse=reuse,stats=stats,seals=seals)


def run(root,case):
    import cv2
    from evidenweft_runtime import relations as r
    from trials import NAMES,verify
    if case=='control':
        src=root/'control.mkv'
    elif case in ('298','381') and verify(root/(NAMES[case]+'.mp4'),case)=='matched':
        src=root/(NAMES[case]+'.mp4')
    else:
        raise ValueError('BLOCKED')
    source,clock=r.probe_source(src)
    plan=defaultdict(list)
    for name,entries in r.comparison_plan(clock,'scale').items():
        for pair in entries:
            plan[pair].append(name)
    chosen=sorted(plan)[:288]
    prefix={k:plan[k] for k in chosen}
    size=320,max(8,round(source['height']*320/source['width']))
    n=max(j for i,j in chosen)+1
    frames=[]
    for image in r.raster_stream(src,size,n,ordinals=list(range(n))):
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        gray.flags.writeable=False
        frames.append(gray)
    results=[evaluate(r,clock,source,prefix,frames,enabled) for enabled in [False,True,True,False]]
    if any(x['seals']!=results[0]['seals'] for x in results):
        raise ValueError('ordered roots, candidate ranking or witnesses changed')
    print(json.dumps(dict(source=source['sha256'],support=n,total=len(plan),roots=len(prefix),runs=results)))


if __name__=='__main__':
    bind()
    run(Path(sys.argv[1]),sys.argv[2])
