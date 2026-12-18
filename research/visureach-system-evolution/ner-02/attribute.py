"""Bounded layer-attribution wrappers. Count each API; sample shapes/costs.
No video, raw coordinates, query or sampled input digests are output.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys
from threading import local
import time
from contextlib import ExitStack, contextmanager
from unittest.mock import patch



def fs_snapshot():
    import resource
    return dict(rss_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                io={k:int(v) for k,v in (s.split(": ") for s in
                        Path("/proc/self/io").read_text().splitlines())},
                smaps={k:int(v.split()[0]) for k,v in (s.split(": ") for s in
                        Path("/proc/self/smaps_rollup").read_text().splitlines()[1:])
                       if k in {"Pss","Rss"}})


class Meter:
    def __init__(self, deep=False):
        self.sites={}
        self.root=None
        self.scope="root-mixed"
        self.detailed=False
        self.root_trace=Counter()
        self.deep=deep
        self.fingerprints=Counter()
        self.traces=[]
        self.loc=local()
        self.max_traces=12
        self.sample_cap=128
        self.max_digest_bytes=64

    def at(self,scope):
        self.scope=scope

    def new_root(self, i, j, pts, window, modes, ordinal):
        if self.detailed:
            self.finish_root()
        self.scope="root-mixed"
        self.root=(i,j,int(pts[0]),int(pts[1]),window,tuple(modes))
        self.detailed=self.deep and (ordinal in (0,15,31,127,287) or ordinal%509==0) and len(self.traces)<self.max_traces

    def finish_root(self):
        self.traces.append(dict(indices=list(self.root[:2]),window=self.root[4],modes=self.root[5],
                           sites_and_counts=dict(self.root_trace),
                           exact_small_fingerprint_revisits=sum(n-1 for n in self.fingerprints.values()),
                           unique_small_fingerprints=len(self.fingerprints)))
        self.root_trace.clear()
        self.fingerprints.clear()
        self.detailed=False

    def wrap(self, fn, operation, get_stage=None):
        def measured(*a, **kw):
            if getattr(self.loc,"busy",False):
                return fn(*a,**kw)
            self.loc.busy=True
            caller=sys._getframe(1)
            code=caller.f_code
            key=operation, code,caller.f_lasti,self.scope
            row=self.sites.get(key)
            if row is None:
                path=Path(code.co_filename)
                row=dict(site=f"{operation}:{path.name}:{code.co_name}:{caller.f_lineno}@{caller.f_lasti}/{self.scope}",
                         callee=operation,scope=self.scope,module=caller.f_globals.get("__name__","unknown"),
                         function=code.co_name,line=caller.f_lineno,count=0,norms=0,flow_points=0,
                         sample_n=0,sample_cpu_ns=0,sample_wall_ns=0,shapes=Counter(),
                         stage=get_stage() if get_stage else "relationship_roots")
                self.sites[key]=row
            row["count"]+=1
            n=row["count"]
            timing = n<=2 or n%127==0
            if timing:
                cpu=time.thread_time_ns()
                wall=time.perf_counter_ns()
            try:
                v=fn(*a,**kw)
                if timing:
                    row["sample_cpu_ns"]+=time.thread_time_ns()-cpu
                    row["sample_wall_ns"]+=time.perf_counter_ns()-wall
                    row["sample_n"]+=1
                if operation=="norm":
                    row["norms"]+=int(getattr(v,"size",1))
                    data=a[0]
                else:
                    data=a[2]
                    row["flow_points"]+=len(data) if data is not None else 0
                if self.detailed:
                    self.root_trace[row["site"]]+=1
                if ((n<=4 or n%997==0) and len(row["shapes"])<self.sample_cap):
                    shape=tuple(getattr(data,"shape",()))
                    layout=tuple(getattr(data,"strides",()))
                    dtype=str(getattr(data,"dtype",type(data).__name__))
                    path=" > ".join(context(caller))
                    args=repr((tuple(a[1:]),kw)) if operation=="norm" else repr(
                       (tuple(getattr(x,"shape",()) for x in a[:4]),kw))
                    signature=repr((shape,layout,dtype,args,path))
                    row["shapes"][signature[:650]]+=1
                if (self.detailed and operation=="norm" and caller.f_code.co_name in {"relation_rows"}
                    and getattr(data,"nbytes",0) <= self.max_digest_bytes and len(self.fingerprints)<4096
                    and hasattr(data,"tobytes")):
                    # Equality is intraroot and byte-exact, but SHA records are discarded,
                    # not returned. Without provenance, revisit counts are not a cache proposal.
                    sig=(row["site"],str(data.dtype),data.shape,data.strides,
                         repr(a[1:]),repr(kw),sha256(data.tobytes()).digest())
                    self.fingerprints[sig]+=1
                return v
            finally:
                self.loc.busy=False
        return measured

    def report(self):
        if self.detailed:
            self.finish_root()
        rows=sorted(self.sites.values(),key=lambda x:(-x["count"],x["site"]))
        return dict(norm_calls=sum(r["count"] for r in rows if r["callee"]=="norm"),
                    logical_norms=sum(r["norms"] for r in rows),
                    lk_calls=sum(r["count"] for r in rows if r["callee"]=="lk"),
                    lk_input_points=sum(r["flow_points"] for r in rows),
                    sites=rows,representative_roots=self.traces,
                    sampling="CPU/wall first two then every 127th site hit (diagnostic); shapes first 4 and every 997th, separate provenance probe")


def context(frame):
    for _ in range(8):
        if frame is None:
            return
        yield frame.f_code.co_name
        frame=frame.f_back


@contextmanager
def install(m):
    import cv2
    import numpy as np
    with ExitStack() as s:
        s.enter_context(patch.object(np.linalg,"norm",m.wrap(np.linalg.norm,"norm")))
        s.enter_context(patch.object(cv2,"calcOpticalFlowPyrLK",m.wrap(cv2.calcOpticalFlowPyrLK,"lk")))
        yield
