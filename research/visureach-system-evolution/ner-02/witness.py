"""Exact root-local reuse of a witnessed support decision, no evidence authority."""
from collections import Counter
import inspect
import math
import struct

NATIVE="                if path is not None and np.linalg.norm(path[-1] - q) <= 2.25:\n"
REPLACEMENT="""                if path is not None and check(path,p,q,decisions):
"""


def prepare(native,stats,limit):
    if type(limit) is not int or not 0<=limit<=4096:
        raise ValueError("root limit")
    mods=dict(native.__globals__)
    np=mods["np"]
    def check(path,p,q,decisions):
        stats["eligibility_checks"]+=1
        if not limit or type(q) is not list or len(q)!=2 or any(
                type(v) is not float or not math.isfinite(v) for v in q):
            stats["norm_evaluations"]+=1
            return np.linalg.norm(path[-1]-q)<=2.25
        # This dictionary belongs to one witness_pair call; tracked point,
        # frame range and full support bytes remain pinned to that call.
        key=(tuple(p),struct.pack("=dd",*q))
        if key in decisions:
            stats["exact_hits"]+=1
            return decisions[key]
        stats["norm_evaluations"]+=1
        answer=np.linalg.norm(path[-1]-q)<=2.25
        if len(decisions)<limit:
            decisions[key]=answer
            stats["peak_entries"]=max(stats["peak_entries"],len(decisions))
        else:
            stats["cap_misses"]+=1
        return answer
    src=inspect.getsource(native)
    anchor="    known = {p:"
    if src.count(NATIVE)!=1 or src.count(anchor)!=1:
        raise ValueError("unexpected witness arm")
    src=src.replace(NATIVE,REPLACEMENT).replace(anchor,"    decisions = {}\n"+anchor)
    mods.update(check=check)
    exec(compile(src,"<root-local witness predicates>","exec"),mods)
    return mods[native.__name__]


def check():
    from copy import deepcopy
    import json
    from unittest.mock import patch
    import numpy as np
    from evidenweft_runtime import relations as r
    raw=[{"supports":[[[[0.,0.],[2.25,0.]],[[0.,0.],[2.25000000000001,0.]],
                       [[1.,0.],[1.,0.]]],[[[2.,0.],[2.,0.]],[[0.,0.],[2.25,0.]]]]}]*2
    obs=[deepcopy(o) for o in raw]
    def paths(grays,i,j,starts):
        return np.repeat(np.array(starts,np.float32)[:,None,:],2,axis=1), np.array([True,True,False])
    stats=Counter()
    with patch.object(r,"track_bank",paths):
        r.witness_pair({"frame_indices":[0,1]},(),obs)
        for cap in (0,1,4,128):
            b=[deepcopy(o) for o in raw]
            prepare(r.witness_pair,stats,cap)({"frame_indices":[0,1]},(),b)
            assert json.dumps(obs)==json.dumps(b)
            # Reusable truth, not aliases in delivered row paths.
            assert b[0]["paths"][0][0] is not b[1]["paths"][0][0]
    assert stats["exact_hits"] and stats["cap_misses"]
    # Repeat the same starts and targets, but with a different image-derived
    # trajectory. A cross-call cache would return the prior root's result.
    def moved(grays,i,j,starts):
        p,alive=paths(grays,i,j,starts)
        p[:,-1,0]+=40
        return p,alive
    with patch.object(r,"track_bank",paths):
        reusable=prepare(r.witness_pair,Counter(),128)
    a=[deepcopy(o) for o in raw]
    reusable({"frame_indices":[0,1]},(),a)
    reusable.__globals__["track_bank"]=moved
    later=[deepcopy(o) for o in raw]
    reusable({"frame_indices":[1,2]},(),later)
    assert any(o["paths"][0] for o in a) and not any(o["paths"][0] for o in later)
    print(json.dumps(stats))

if __name__=="__main__":
    check()
