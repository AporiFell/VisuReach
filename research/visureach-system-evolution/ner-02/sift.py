"""Exploratory exact SIFT-vs-LK existence query, with bounded native batches."""
from collections import Counter
import inspect


def clear_np(left,right,np,stats,block=32):
    """For each left point: does every right point have L2 >= 4?"""
    if type(block) is not int or not 1<=block<=64:
        raise ValueError("unsupported block")
    def original():
        stats["fallback_calls"]+=1
        stats["exact_norms"]+=len(left)*len(right)
        stats["native_batches"]+=1
        return np.linalg.norm(left[:,None]-right[None,:],axis=2).min(axis=1)>=4
    if (not isinstance(left,np.ndarray) or not isinstance(right,np.ndarray)
        or left.ndim!=2 or right.ndim!=2 or left.shape[1]!=2 or right.shape[1]!=2
        or len(left)==0 or len(right)==0 or len(right)>1024
        or left.dtype!=right.dtype or left.dtype not in (np.float32,np.float64)
        or not np.isfinite(left).all() or not np.isfinite(right).all()
        or np.max(np.abs(left))>1e6 or np.max(np.abs(right))>1e6):
        return original()
    keep=np.ones(len(left),dtype=bool)
    stats["pairs_possible"]+=len(left)*len(right)
    for a in range(0,len(left),block):
        # Each subtraction has same dtype and operands as the frozen full tensor.
        delta=left[a:a+block,None,:]-right[None,:,:]
        near=(np.abs(delta[:,:,0])<=8)&(np.abs(delta[:,:,1])<=8)
        u,v=np.nonzero(near)
        stats["block_bytes_peak"]=max(stats["block_bytes_peak"],
                delta.nbytes+near.nbytes+u.nbytes+v.nbytes)
        stats["screen_blocks"]+=1
        stats["elided_norms"]+=near.size-len(u)
        if len(u):
            # Same sqrt, dtype and two-element add as axis=2. A discarded
            # pair has a component magnitude >8; even with roundoff it
            # cannot change the original min>=4 predicate. Never skip NaN.
            coords=delta[u,v]
            hit=np.linalg.norm(coords,axis=1)<4
            keep[a+u[hit]]=False
            stats["native_batches"]+=1
            stats["exact_norms"]+=len(u)
            stats["gathered_bytes"]+=coords.nbytes
    return keep


def replace(native, stats, active):
    body=inspect.getsource(native)
    env=dict(native.__globals__)
    np=env["np"]
    old=[("np.linalg.norm(aa[:, None] - start[None, :], axis=2).min(axis=1) >= 4","aa,start"),
         ("np.linalg.norm(bb[:, None] - end[None, :], axis=2).min(axis=1) >= 4","bb,end")]
    for anchor,args in old:
        if body.count(anchor)!=1:
            raise ValueError("wrong frozen correspondence body")
        body=body.replace(anchor,"clear_np_pilot("+args+")")
    def evaluate(a,b):
        if active:
            return clear_np(a,b,np,stats)
        stats["pairs_possible"]+=len(a)*len(b)
        stats["exact_norms"]+=len(a)*len(b)
        stats["native_batches"]+=1
        return np.linalg.norm(a[:,None]-b[None,:],axis=2).min(axis=1)>=4
    env["clear_np_pilot"]=evaluate
    exec(compile(body,"<sift-lk local predicate>", "exec"),env)
    return env[native.__name__]


def check():
    import json
    import numpy as np
    rg=np.random.default_rng(1494)
    cases=[]
    for dt in (np.float32,np.float64):
        z=dt(4)
        q=np.array([[0,0],[np.nextafter(z,dt(0)),0],[4,0],[-4,0],[2,2],
                   [4.,3.],[np.nextafter(z,dt(8)),0],[np.nan,0],[np.inf,1]],dtype=dt)
        x=np.array([[0,0],[100,100],[1e8,1e8]],dt)
        cases.extend(((q[:7],x[:2]),(q,x[:2]),(q[:7],x)))
        for n in (1,7,32,33,69,97):
            for m in (1,4,16,128,300):
                a=rg.normal(16,50,(n,2)).astype(dt)
                b=rg.normal(16,50,(m,2)).astype(dt)
                cases.append((a,b))
                cases.append((a[::2,::-1],b[::-2,::-1]))
    s=Counter()
    for a,b in cases:
        expected=np.linalg.norm(a[:,None]-b[None,:],axis=2).min(axis=1)>=4
        assert np.array_equal(clear_np(a,b,np,s),expected)
    assert s["elided_norms"]>0 and s["exact_norms"]>0 and s["fallback_calls"]==4
    print(json.dumps(dict(cases=len(cases),stats=s)))

if __name__=="__main__":
    check()
