"""Isolate immutable R3/R4 group-prefix reuse. Does not install into any host."""
import hashlib, inspect, itertools, json, os, sys, time
from collections import Counter
from pathlib import Path
from lifecycle import construct, encode
import numpy as np, cv2
sys.path.insert(0, os.environ['Q5_EW'])
from evidenweft_runtime import relations as r
from evidenweft_runtime.indexing import _attach_runtime_paths
from p1.core import Parameters, pair_metrics
import paged, request, measurements

SOURCE = '3babf618841cea0800bd4c6bf94d86ce455cc7e53cd351f64e0a80d6598f3895'
REL = '96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f'

def split():
    if hashlib.sha256(Path(r.__file__).read_bytes()).hexdigest() != REL:
        raise ValueError('unexpected EW implementation')
    fn = r.relation_rows
    src = inspect.getsource(fn)
    before = src[src.index('    candidates = []'):src.index('    posed:')]
    # Same exact per-vector norm call on immutable input, once per group.
    before = paged.change(before,'    moving = [g["before"] for g in groups if np.linalg.norm(g["delta"]) >= 2.25]',
       '    norms = {id(g):np.linalg.norm(g["delta"]) for g in groups}\n'
       '    moving = [g["before"] for g in groups if norms[id(g)] >= 2.25]')
    before = paged.change(before, 'max(np.linalg.norm(u["delta"]), np.linalg.norm(v["delta"]))',
                          'max(norms[id(u)], norms[id(v)])')
    sort = 'sorted(candidates, key=lambda c: -c[0])'
    prep = construct(fn, 'def relation_rows(groups):\n'+before+'    return '+sort+'\n')
    after = 'def relation_rows(candidates,a,b,reference,hulls,fit_fn):\n'+src[src.index('    posed:'):]
    return prep, construct(fn,paged.change(after,sort,'candidates'))

def main(file):
    cv2.setNumThreads(1)
    _attach_runtime_paths(measurements.tree())
    from local_observation import fit, correspond
    stream,clock = r.probe_source(file)
    if stream['sha256'] != SOURCE:
        raise ValueError('expected authorized intact #381')
    all_pairs = sorted({x for arm in r.comparison_plan(clock).values() for x in arm})
    assert len(all_pairs)==27881
    pairs = all_pairs[:288]
    needed = max(j for i,j in pairs)+1
    size = (320, round(320*stream['height']/stream['width']))
    frames = [cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
              for im in r.raster_stream(file,size,needed,ordinals=list(range(needed)))]
    prep,tail = split()
    params = Parameters()
    def phase(a,b):
        m = pair_metrics(a,b,params)
        return {k:m[k] for k in ('dx','dy','registration_valid','motion_supported','residual_ratio')}
    info = Counter()
    hist = Counter()
    stats = [Counter() for _ in range(4)]
    cache = {}
    digest = hashlib.sha256()
    for i,j in pairs:
        a,b,err,meth,_ = r.source_tracks(frames,i,j,cache,correspond,clock[j]['seconds']-clock[i]['seconds'])
        move = np.linalg.norm(b-a,axis=1)
        if len(move)==0 or np.count_nonzero(move >= 1.65)<3:
            info['inactive']+=1
            continue
        groups=r.describe_groups(a,b,err,meth,'coherent')
        ref,hulls=r.reference_model(a,b,frames[i].shape,frames[i],frames[j],phase)
        info['active']+=1
        hist[len(groups)]+=1
        info['unique_group_pairs']+=len(groups)*(len(groups)-1)//2
        expected = None
        for n,mode in enumerate(('original','shared','shared','original')):
            t,w=time.process_time_ns(),time.perf_counter_ns()
            if mode=='original':
                r3 = r.relation_rows(groups,a,b,None,None,fit)
                r4 = r.relation_rows(groups,a,b,ref,hulls,fit)
            else:
                candidates=prep(groups)
                r3=tail(candidates,a,b,None,None,fit)
                r4=tail(candidates,a,b,ref,hulls,fit)
                del candidates
            stats[n]['cpu_ns']+=time.process_time_ns()-t
            stats[n]['wall_ns']+=time.perf_counter_ns()-w
            raw=encode([i,j,r3,r4])
            if expected is None:
                expected=raw
                digest.update(raw)
                info['R3']+=len(r3)
                info['R4']+=len(r4)
            if raw!=expected:
                raise ArithmeticError('prefix divergence')
            del r3,r4
    print(json.dumps(dict(source_sha=SOURCE, scope='isolated R3+R4 relation_rows on prefix of actual #381 plan; excludes feature preparation, R1, reference_model, E, persistence, proof',
            affinity=sorted(os.sched_getaffinity(0)),load_end=os.getloadavg(),
            opencv=cv2.__version__, numpy=np.__version__, comparison_count=len(pairs),
            prepared_frames=needed,group_hist=hist,counts=info,
            digest=digest.hexdigest(),order='ABBA within each active pair, A native, B shared prefix and precomputed norms',cost=stats),
            indent=2,sort_keys=True))
if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
