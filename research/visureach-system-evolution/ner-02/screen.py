"""Optional bounded screening for exact pinned R1/R3/R4 candidate prefixes.

The original float64 norm still runs for every retained candidate. It is never
replaced by squared distance or a new norm on values used in ranking.
"""
from collections import Counter
from itertools import combinations
import inspect
from hashlib import sha256
from pathlib import Path

PROBE="015477f0e60623310f5e6df7fe630c898cc0406d17d8824f1b188bec23e93e64"
REL="96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f"
EW="323df669bb806984e18c25b3a75756504d646491"


def screen_pairs(groups, stats, np):
    n=len(groups)
    stats["pairs_possible"] += n*(n-1)//2
    # Small groups and unsupported types/layouts use the actual original loop.
    # Ordinary group records hold two built-in floats produced by median.tolist().
    if n < 8 or n > 512 or any(type(g["before"]) is not list or len(g["before"])!=2 or
                      any(type(x) is not float for x in g["before"]) for g in groups):
        stats["fallback_prefixes"] += 1
        yield from combinations(groups,2)
        return
    xy=np.asarray([g["before"] for g in groups],dtype=np.float64)
    if not np.isfinite(xy).all() or np.max(np.abs(xy))>1e6:
        stats["fallback_prefixes"] += 1
        yield from combinations(groups,2)
        return
    stats["bounded_prefixes"] += 1
    # In binary64 finite range |dx|,|dy| <= 2e6. The worst rounded scalar
    # sqrt(dot(d,d)) cannot cross either guarded margin. No branch at 15/112
    # is decided by this screen. No ordering or threshold is approximated.
    stats["coordinate_bytes"] += xy.nbytes
    for i,u in enumerate(groups[:-1]):
        delta=xy[i]-xy[i+1:]
        np.abs(delta,out=delta)
        far=(delta[:,0]>128)|(delta[:,1]>128)
        near=(delta[:,0]<=8)&(delta[:,1]<=8)
        keep=np.flatnonzero(~(near|far))
        stats["pairs_far_elided"] += int(far.sum())
        stats["pairs_near_elided"] += int(near.sum())
        stats["screen_blocks"] += 1
        stats["peak_delta_bytes"]=max(stats["peak_delta_bytes"],delta.nbytes)
        for j in keep:
            yield u,groups[i+1+int(j)]


def improve(prep, stats):
    anchor="for u, v in combinations(groups, 2):"
    src=inspect.getsource(prep)
    if src.count(anchor)!=1:
        raise ValueError("unexpected rank producer")
    src=src.replace(anchor,"for u, v in screening(groups):")
    env=dict(prep.__globals__)
    env["screening"]=lambda g:screen_pairs(g,stats,env["np"])
    exec(compile(src,inspect.getsourcefile(prep) or "<screen>", "exec"),env)
    return env[prep.__name__]


def approaches():
    # The U5 split function is already used by U6 A / U8. It is not this study's gain.
    import pair_probe
    from evidenweft_runtime import relations as r
    if sha256(Path(pair_probe.__file__).read_bytes()).hexdigest()!=PROBE:
        raise ValueError("unfrozen shared-prefix source")
    if sha256(Path(r.__file__).read_bytes()).hexdigest()!=REL:
        raise ValueError("unfrozen measurement source")
    # The predecessor creates an exec'd Python function that inspect cannot
    # read back. Capture its exact input source with no runtime-state changes.
    from unittest.mock import patch
    import linecache
    construct=pair_probe.construct
    def tracked(f,src,**kwargs):
        out=construct(f,src,**kwargs)
        if src.startswith("def relation_rows(groups):"):
            name="<ner02-original-prefix>"
            linecache.cache[name]=(len(src),None,src.splitlines(keepends=True),name)
            env=dict(out.__globals__)
            exec(compile(src,name,"exec"),env)
            return env[out.__name__]
        return out
    with patch.object(pair_probe,"construct",tracked):
        return pair_probe.split()


def check():
    import json
    import numpy as np
    from random import Random
    from evidenweft_runtime import relations as frozen
    prep,tail=approaches()
    stats=Counter()
    better=improve(prep,stats)
    rng=Random(4017)
    def g(i,x,y):
        return dict(id=i,before=[float(x),float(y)],after=[float(x+i%5),float(y+i%3)],
                    delta=[float(i%5),float(i%3)],spread_px=0.0,track_uncertainty_px=0.5,
                    points=[i, i+1, i+2])
    cases=[]
    for _ in range(41):
        cases.append([g(i,rng.uniform(-30,300),rng.uniform(-15,185)) for i in range(8+_*2)])
    cases.append([g(i,p,0) for i,p in enumerate([0,8,15,np.nextafter(15.,0),np.nextafter(15.,100),
                                      112,np.nextafter(112.,150),128,129,250])])
    cases.append([g(i,x,0) for i,x in enumerate([0,2,4,8,80,100,140,250,450,1e7])])
    # Non-finite values never enter the prefilter (native fallback). Original
    # serialization may reject a measurement; test the bypass independently.
    out=list(screen_pairs([g(i,x,0) for i,x in enumerate([0,2,3,4,5,8,np.inf,np.nan])],Counter(),np))
    assert len(out)==28
    def flatten(p):
        return [(v.hex(),a["id"],b["id"],serialize(x),serialize(y),qual,state)
                  for v,a,b,x,y,qual,state in p]
    def serialize(a):
        return (a.dtype.str,a.tobytes())
    enc=lambda x:json.dumps(x,allow_nan=False,separators=(",",":"))
    ref=dict(chosen=dict(name="identity",matrix=[[1.,0.,0.],[0.,1.,0.]],median_error_px=0.))
    hull=np.array([[[-100.,-100.]],[[2000.,-100.]],[[2000.,2000.]],[[-100.,2000.]]],np.float32)
    for groups in cases:
        a=prep(groups)
        b=better(groups)
        assert flatten(a)==flatten(b)
        for r,h in ((None,None),(ref,(hull,hull))):
            args=(np.empty((0,2)),np.empty((0,2)),r,h,None)
            assert enc(tail(a,*args))==enc(tail(b,*args))==enc(frozen.relation_rows(groups,*args))
    assert stats["pairs_near_elided"] and stats["pairs_far_elided"] and stats["fallback_prefixes"]
    print(enc(dict(cases=len(cases),exact_tails=len(cases)*2,controls=stats)))

if __name__=="__main__":
    check()
