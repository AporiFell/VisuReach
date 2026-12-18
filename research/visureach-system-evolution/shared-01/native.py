"""Isolated alternative LK backend. Never feeds the measurement/evidence session."""
from collections import Counter
import ctypes as c
import argparse
import json
from pathlib import Path
import time

import cv2
import numpy as np

from lane import setup, compile_loop
from shared import clone
from planner import require
import sift


class Batch:
    def __init__(self, so, frames, capacity, audit=False):
        self.lib = c.CDLL(str(so.resolve()))
        self.lib.create_bank.argtypes = [c.c_int]
        self.lib.create_bank.restype = c.c_void_p
        self.lib.run_pair.argtypes = [c.c_void_p]+[c.c_int]*6+[c.c_void_p]*8
        self.lib.run_pair.restype = c.c_int
        self.lib.release_bank.argtypes = [c.c_void_p, c.c_void_p]
        self.lib.release_bank.restype = None
        self.bank = self.lib.create_bank(capacity)
        require(self.bank, "native allocation")
        self.frame_ids = {id(g):i for i,g in enumerate(frames)}
        self.pending = None
        self.audit, self.count = audit, Counter()

    def __getattr__(self, key):
        return getattr(cv2, key)

    def finish(self):
        values = (c.c_int64*3)()
        self.lib.release_bank(self.bank, values)
        self.bank = None
        self.count.update(dict(zip(("builds","hits","build_ns"), values)))
        require(self.pending is None, "unconsumed reverse")
        return self.count

    def calcOpticalFlowPyrLK(self, a,b,points,dst,**kw):
        w = kw["winSize"][0]
        require(w in (13,15) and dst is None and kw == dict(winSize=(w,w),maxLevel=2),
                "flow parameters")
        if self.pending is not None:
            x,y,m,win,rev,back = self.pending
            self.pending = None
            require(x is a and y is b and m is points and w == win, "unexpected reverse")
            return rev,back,None   # these three pinned sites discard reverse error
        p = np.ascontiguousarray(points)
        n = len(p)
        require(a.shape == b.shape and a.ndim == 2 and a.dtype == b.dtype == np.uint8 and
                a.flags.c_contiguous and b.flags.c_contiguous and p.shape == (n,1,2) and
                p.dtype == np.float32 and n > 0, "input layout")
        m,rev = np.empty_like(p), np.empty_like(p)
        ok,back = np.empty((n,1),np.uint8), np.empty((n,1),np.uint8)
        err = np.zeros((n,1),np.float32)
        i,j = self.frame_ids[id(a)],self.frame_ids[id(b)]
        ptrs = [x.ctypes.data for x in (a,b,p,m,ok,err,rev,back)]
        t = time.perf_counter_ns()
        require(self.lib.run_pair(self.bank,*a.shape,i,j,w,n,*ptrs) == 0, "C++ flow")
        self.count["pair_ns"] += time.perf_counter_ns()-t
        self.count["pairs_"+str(w)] += 1
        self.count["points"] += n
        if self.audit:
            q,u,e = cv2.calcOpticalFlowPyrLK(a,b,p,None,**kw)
            r,v,_ = cv2.calcOpticalFlowPyrLK(b,a,q,None,**kw)
            # Error is undefined on a failed forward status. All coordinates,
            # including those fed into the reverse call, must agree bit for bit.
            for key,lhs,rhs in (("forward",m,q),("reverse",rev,r),("ok",ok,u),
                                ("back",back,v),("error",err[u==1],e[u==1])):
                if lhs.tobytes()!=rhs.tobytes():
                    self.count["different_"+key] += 1
            m,ok,err,rev,back = q,u,e,r,v
        self.pending = b,a,m,w,rev,back
        return m,ok,err


def run(root,so,mode,order):
    r,src,clock,pairs,frames,info = setup(root,"298",mode)
    for arm in order:
        bank, counters = None, Counter()
        source = r.source_tracks
        if arm in ("screen","combined","audit"):
            source = sift.replace(source,counters,True)
        hooks = dict(source_tracks=source)
        if arm in ("pair","pyramid","combined","audit"):
            bank = Batch(so,frames,0 if arm=="pair" else 64,arm=="audit")
            hooks.update(source_tracks=clone(source,cv2=bank),
                         fit_point_support=clone(r.fit_point_support,cv2=bank),
                         witness_pair=clone(r.witness_pair,track_bank=clone(r.track_bank,cv2=bank)))
        fn,n,d = compile_loop(r,src,clock,pairs,frames,hooks,True)
        t,cpu = time.perf_counter(), time.process_time()
        try:
            fn()
        finally:
            if bank:
                counters.update(bank.finish())
        require(n["roots"] == len(pairs),"incomplete roots")
        print(json.dumps(dict(arm=arm,info=info,counts=n,metrics=counters,
                              wall=time.perf_counter()-t,cpu=time.process_time()-cpu,
                              seal=d.hexdigest())),flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("media",type=Path)
    parser.add_argument("so",type=Path)
    parser.add_argument("--roots",choices=("8","96","all"),default="96")
    parser.add_argument("--order",nargs="+",default=["stock","audit","pair","pyramid","pyramid","pair"],
                        choices=["stock","audit","pair","pyramid","screen","combined"])
    a=parser.parse_args()
    run(a.media,a.so,a.roots,a.order)
