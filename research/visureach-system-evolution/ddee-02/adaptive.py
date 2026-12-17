"""DDEE-02 exact-source, process-isolated research state and native handoff."""
from collections import OrderedDict, Counter
from dataclasses import replace
from fractions import Fraction
from hashlib import file_digest, sha256
import gzip
import inspect
import json
from math import ceil
from pathlib import Path
from time import perf_counter_ns
from types import FunctionType

import closure
from closure import Grant, Query, Target, project, wire
from executor import Criterion, Demand, PIN
from planner import require

REL = "96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f"
CW = ("R0","R1","R3","R4","E")

def digest_binding(source_clock):
    return sha256(wire(source_clock)).hexdigest()

def seal(path):
    with Path(path).open("rb") as f:
        return file_digest(f,"sha256").hexdigest()

def insert_once(s,a,b):
    require(s.count(a)==1, "unreviewed source anchor: "+a)
    return s.replace(a,b,1)

class ClockLease:
    """Private exact source/clock from a real trusted probe; never a model-supplied clock."""
    def __init__(self,rel,path,expected):
        self.path=Path(path).resolve(strict=True)
        self.identity=self.stat()
        meta,clock=rel.probe_source(self.path)
        require(meta["sha256"]==expected and self.stat()==self.identity,
                "media changed during initial clock probe")
        self.value=wire([meta,clock])
        self.source=expected
        self.epoch=None
    def stat(self):
        s=self.path.stat()
        return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns
    def snapshot(self):
        return tuple(json.loads(self.value))
    def use(self,path,grant):
        require(Path(path)==self.path and grant.source==self.source and grant.authorized,
                "clock grant mismatch")
        token=(grant.task,grant.epoch,grant.source)
        require(self.epoch is None or self.epoch==token,"clock lease crossed task or grant epoch")
        require(self.stat()==self.identity and seal(self.path)==self.source and self.stat()==self.identity,
                "clock lease source changed")
        self.epoch=token
        return self.snapshot()

def use_demand(path,meta,clock,grant,full,lease):
    if lease is None:
        return Demand(path,meta,clock,grant,lambda g:g==grant,full)
    require(type(lease) is ClockLease and seal(closure.__file__)==PIN
            and seal(inspect.getfile(Demand))=="2f0430d084b7056720bc04d6fe559de0d42b91ec6c98f9bc90fc70f54c1595a0",
            "unreviewed clock lease ABI")
    import textwrap
    init=textwrap.dedent(inspect.getsource(closure.Task.__init__))
    init=insert_once(init,"r.probe_source(self.path)","_clock(self.path,grant)")
    env=dict(vars(closure),_clock=lease.use)
    exec(compile(init,"<pinned task clock-lease initialization>","exec"),env)
    import types
    carrier=types.SimpleNamespace(**vars(closure))
    carrier.Task=type("LeasedTask",(closure.Task,),{"__init__":env["__init__"]})
    fn=Demand.__init__
    ctor=FunctionType(fn.__code__,fn.__globals__|{"closure":carrier},argdefs=fn.__defaults__)
    ctor.__kwdefaults__=fn.__kwdefaults__
    obj=object.__new__(Demand)
    ctor(obj,path,meta,clock,grant,lambda g:g==grant,full)
    return obj

class LRU:
    def __init__(self, limit):
        self.limit=limit
        self.map=OrderedDict()
        self.n=0
        self.peak=0
        self.evictions=0
    def __contains__(self,key):
        return key in self.map
    def __getitem__(self,key):
        self.map.move_to_end(key)
        return self.map[key][0]
    def __setitem__(self,key,value):
        def size(x):
            if isinstance(x,tuple):return 64+sum(size(y) for y in x)
            if x is None:return 32
            # This is immutable array payload accounting only.
            x.flags.writeable=False
            return x.nbytes+64
        cost=size(value)
        if cost>self.limit:return
        if key in self.map:
            self.n-=self.map.pop(key)[1]
        while self.n+cost>self.limit:
            self.n-=self.map.popitem(last=False)[1][1]
            self.evictions+=1
        self.map[key]=(value,cost)
        self.n+=cost
        self.peak=max(self.peak,self.n)
    def clear(self):
        self.map.clear()
        self.n=0

class Visual:
    """Analysis rasters only: task-private; never supplied to independent verification."""
    def __init__(self, rel, path, grant, mode, limits=(64<<20,24<<20,24<<20)):
        require(mode in ("rows","warm","features"),"visual mode")
        self.rel,self.path,self.grant,self.mode=rel,Path(path),grant,mode
        self.binding=None
        self.bgr,self.gray,self.feature=[LRU(x) for x in limits]
        self.count=Counter()
        self.timing=Counter()
        self.closed=False
    def bind(self,task):
        require(self.binding is None and task.grant==self.grant
                and task.path==self.path,"wrong visual binding")
        self.binding=task.base
        self.size=(320,max(8,round(320*task.source["height"]/task.source["width"])))
    def guard(self, path=None, size=None):
        require(not self.closed and self.binding is not None
                and (path is None or Path(path)==self.path)
                and (size is None or tuple(size)==self.size), "foreign raster")
    def read(self,path,size,ids,*args,**kw):
        self.guard(path,size)
        require(not args and not kw,"research read requires pinned BGR contract")
        working={} if self.mode=="rows" else {("bgr24",k):self.bgr[k] for k in ids if k in self.bgr}
        self.count["bgr_hits"]+=len(working)
        t=perf_counter_ns()
        images,n=self.rel.read_rasters(path,size,ids,shared_pool=working)
        self.timing["decode"]+=perf_counter_ns()-t
        self.count["emitted_bgr"]+=n
        require(set(images)==set(ids) and all(x.dtype.name=="uint8" and x.flags.c_contiguous
                and x.shape==(self.size[1],self.size[0],3) for x in images.values()),
                "raster mismatch")
        if self.mode!="rows":
            for k, a in images.items():
                if k not in self.bgr:
                    self.bgr[k]=a
        return images,n
    def grays(self,rasters,cv2):
        self.guard()
        result={}
        t=perf_counter_ns()
        for i,b in rasters.items():
            if self.mode!="rows" and i in self.gray:
                result[i]=self.gray[i]
                self.count["gray_hits"]+=1
            else:
                g=cv2.cvtColor(b,cv2.COLOR_BGR2GRAY)
                result[i]=g
                self.count["gray_materialized_bytes"]+=g.nbytes
                if self.mode!="rows":
                    self.gray[i]=g
        self.timing["gray"]+=perf_counter_ns()-t
        return result
    def tracks(self,grays,i,j,local,correspond,dt):
        if self.mode!="features":
            return self.rel.source_tracks(grays,i,j,local,correspond,dt)
        # No LK/SIFT match sharing across root directions/elapsed time. Only
        # GFTT/SIFT on the exact pinned full-plane gray ordinal are reused.
        visual=self
        class ReadOnlyFeatureMemo:
            def __contains__(self,k):
                if k in local:
                    return True
                if k in visual.feature:
                    visual.count["feature_hits"]+=1
                    local[k]=visual.feature[k]
                    return True
                return False
            def __getitem__(self,k):
                return local[k]
            def __setitem__(self,k,v):
                require(k[0] in ("gftt","sift") and k[1] in (i,j),"unreviewed feature")
                visual.count["feature_builds"]+=1
                visual.feature[k]=v
                local[k]=v
        return self.rel.source_tracks(grays,i,j,ReadOnlyFeatureMemo(),correspond,dt)
    def snapshot(self):
        return dict(self.count,retained=self.bgr.n+self.gray.n+self.feature.n,
                    retained_parts=[q.n for q in (self.bgr,self.gray,self.feature)],
                    peak_parts=[q.peak for q in (self.bgr,self.gray,self.feature)],
                    evictions=sum(q.evictions for q in (self.bgr,self.gray,self.feature)))
    def close(self):
        self.closed=True
        for q in (self.bgr,self.gray,self.feature):q.clear()

class Proxy:
    def __init__(self,r,read):
        self.r,self.read_rasters=r,read
    def __getattr__(self,k):
        return getattr(self.r,k)

def chunk_ns(owner,key):
    def elapsed():
        now=perf_counter_ns()
        dt=now-owner.mark
        owner.timing[key]+=dt
        owner.mark=now
    return elapsed

class Tap:
    """Same-file native implementation plus post-root private handoff and timers.

    Only accept a reviewed exact function source. Never monkey-patch the host.
    """
    def __init__(self,rel,*,capture,grant=None,limit=64<<20):
        require(seal(rel.__file__)==REL,"wrong EW relation code")
        self.rel,self.capture,self.grant=rel,capture,grant
        self.binding=None
        self.limit,self.captured_bytes,self.truncated=limit,0,False
        self.rows={}
        self.support=set()
        self.timing=Counter()
        self.cost=[]
        self.root_at=self.mark=0
        src=inspect.getsource(rel.compute_relations)
        for anchor,key in [
            ("    points = [frame_id(","input_auth_manifest"),
            ("    requested = sorted(ordinals)","planning_support"),
            ("    grays: dict[int, np.ndarray] = {}","decoder"),
            ("    params = Parameters()","gray_and_scope"),
            ("    evol = {k: build_evolution(rows)","root_and_witness"),
            ("    domains: list[dict] = []","join"),
            ("    _dump_json(out / "+chr(34)+"routes.json","format"),
            ("    return receipt","materialize")]:
            indent=" "*(len(anchor)-len(anchor.lstrip()))
            src=insert_once(src,anchor,indent+f"_phase({key!r})\n"+anchor)
        if capture:
            a="        outputs = enabled_set if not scoped or (i, j) in emit else set()"
            src=insert_once(src,a,"        _root_open()\n"+a)
            a="        if witness_arms:\n            observations = "
            src=insert_once(src,a,"        observations = {'R3': [], 'R4': []}\n"+a)
            a="        if scoped:\n            item["
            src=insert_once(src,a,"        _root(i, j, item, observations if witness_arms else None)\n"+a)
        a="    if scoped:\n        if root_cache"
        src=insert_once(src,a,"    _support(requested)\n"+a)
        env=dict(vars(rel),_phase=self.phase,_root=self.root,_support=self.add_support,
                 _root_open=self.root_open)
        exec(compile(src,"<pinned scoped capture>","exec"),env)
        self.fn=env["compute_relations"]
    def phase(self,key):
        chunk_ns(self,key)()
    def add_support(self,ids):
        self.support=set(ids)
    def root_open(self):
        self.root_at=perf_counter_ns()
    def root(self,i,j,item,obs):
        # E witness records include unsuccessful paths and empty measured roots.
        self.cost.append((i,j,perf_counter_ns()-self.root_at))
        self.root_at=perf_counter_ns()
        if self.truncated:
            return
        if obs is not None:
            row={k:obs.get(k,[]) for k in ("R3","R4")}
        elif self.query.channel!="E":
            row,=project({"comparisons":[item]},self.query)
        else:
            return
        raw=wire(row)
        if self.captured_bytes+len(raw)>self.limit:
            self.rows.clear()
            self.captured_bytes=0
            self.truncated=True
        else:
            self.rows[i,j]=raw
            self.captured_bytes+=len(raw)
    def run(self,*args,**kwargs):
        self.rows.clear()
        self.cost.clear()
        self.captured_bytes=0
        self.truncated=False
        self.timing.clear()
        self.root_at=self.mark=perf_counter_ns()
        source_clock=kwargs.get("source_binding")
        enabled=kwargs.get("enabled")
        bounds=kwargs.get("bounds_pts")
        self.binding=(Path(args[0]),digest_binding(source_clock),enabled,bounds)
        if self.capture:
            require(source_clock and type(bounds) is list and enabled and len(enabled)==1,
                    "capture requires exact native scoped input")
            self.query=Query(source_clock[0]["sha256"],0,source_clock[0]["time_base"],*bounds,enabled[0])
        return self.fn(*args,**kwargs)

class Adaptive:
    """Past-only cost adviser; no tuning or access to the rest of a trajectory."""
    def __init__(self):
        self.hist=[]
    def explain(self,t,q,roots,all_roots,hot):
        if len(self.hist)<2 or q.channel!="E":
            return dict(action="local",reason="need observed expansion costs")
        prev=self.hist[-1]
        pprev=self.hist[-2]
        if prev["channel"]!=q.channel or pprev["channel"]!=q.channel:
            return dict(action="local",reason="insufficient channel history")
        # Require two successive strict supersets within one native window.
        index=lambda row:{int(t.task.clock[i]["seconds"]//30) for i,j in row}
        if not (pprev["roots"] < prev["roots"] < roots) or len(index(roots))!=1:
            return dict(action="local",reason="no continuing in-window expansion")
        def unit(e):
            span=e[1]-e[0]
            # Empirical root phase divided by witness-length proxy from previous
            # compatible calls, never a flat cost per root.
            return 1+span
        samples=[h["root_ns"]/h["units"] for h in (pprev,prev) if h["units"] and h["root_ns"]>0]
        if not samples or not prev["decoder_ns"]:
            return dict(action="local",reason="insufficient decode or root calibration")
        rem=t.missing(q.channel,all_roots-roots)
        if not rem or index(rem)!=index(roots):
            return dict(action="local",reason="no single-window tail")
        grad=len(roots-prev["roots"])
        # Give an observed next tranche at most one repeat of the last expansion.
        predicted=set(sorted(rem)[:grad])
        if predicted!=rem:
            return dict(action="local",reason="unknown far-tail demand")
        support={i for a,b in rem for i in range(a,b+1)}
        missing_pixels=sum(i not in hot for i in support)
        root_est=sum(unit(e) for e in rem)*max(samples)
        pixel_est=missing_pixels*prev["decoder_ns"]/max(1,prev["emitted"])
        overhead=prev["fixed_ns"]
        extra=int(root_est+pixel_est)
        if extra>=overhead:
            return dict(action="local",reason="tail cost exceeds observed fixed dispatch",tail_ns=extra,fixed_ns=overhead)
        return dict(action="complete_window",reason="past same-window expansion and cheap tail",
                    tail_ns=extra,fixed_ns=overhead,predicted_extra_roots=len(predicted))

def compile_local(graph, grays, verify_hash):
    require(seal(closure.__file__)==PIN,"wrong DDEE-01 closure")
    src=inspect.getsource(closure.Task.evaluate)
    import textwrap
    src=textwrap.dedent(src)
    a="    gray={i:cv2.cvtColor(b,cv2.COLOR_BGR2GRAY) for i,b in rasters.items()}"
    src=insert_once(src,a,"    gray=_grays(rasters,cv2)")
    out=dict(vars(closure),graph=graph,_grays=grays,file_digest=verify_hash)
    exec(compile(src,"<pinned demand visual>","exec"),out)
    return out["evaluate"]

class State:
    def __init__(self,path,meta,clock,grant,full,visual="rows",clock_lease=None):
        self.path,self.meta,self.clock,self.grant=Path(path),meta,clock,grant
        self.task=use_demand(path,meta,clock,grant,full,clock_lease)
        self.r=self.task.task.r
        self.visual=Visual(self.r,path,grant,visual)
        self.visual.bind(self.task.task)
        self.task.task.r=Proxy(self.r,self.visual.read)
        k=self.task.task.calculate
        calculate=FunctionType(k.__code__,k.__globals__|{"source_tracks":self.visual.tracks})
        def timed(*args):
            t=perf_counter_ns()
            try:
                return calculate(*args)
            finally:
                self.visual.timing["roots"]+=perf_counter_ns()-t
        self.task.task.calculate=timed
        def verify_hash(*args,**kwargs):
            t=perf_counter_ns()
            try:
                return file_digest(*args,**kwargs)
            finally:
                self.visual.timing["source_pre"]+=perf_counter_ns()-t
        host_guard=self.task.guard
        def timed_guard(*args,**kwargs):
            t=perf_counter_ns()
            try:
                return host_guard(*args,**kwargs)
            finally:
                self.visual.timing["host_guard"]+=perf_counter_ns()-t
        self.task.guard=timed_guard
        self.task._native=compile_local(self.task.graph,self.visual.grays,verify_hash)
        self.adviser=Adaptive()
    def close(self):
        self.visual.close()
        self.task.close()
    def key(self,ch,e):
        return self.task.task.base,ch,"full-image-plane",("ordered-measurements",),e
    def missing(self,ch,roots):
        return {e for e in roots if self.key(ch,e) not in self.task.task.state}
    def take(self,q,tap,expected_doc,rasters=None,grays=None):
        """Import native data only from current task and exact native projection.

        Stage whole batch, prove digest, then commit; incompatible/absent roots
        remain uncomputed. Import neither scope-owned evidence nor routes.
        """
        self.task.guard()
        expected=(self.path,digest_binding((self.meta,self.clock)),(q.channel,),[q.start_pts,q.end_pts])
        require(tap.capture and tap.grant==self.grant and tap.binding==expected,"foreign native run")
        require(not tap.truncated,"native export exceeds research payload budget")
        roots,competition,reason=self.task.plan.roots(q)
        requested=set(roots)
        if q.channel=="E" and not reason:
            wide=replace(q,start_pts=self.task.plan.pts[0],end_pts=self.task.plan.pts[-1])
            all_roots,_,why=self.task.plan.roots(wide)
            require(not why,"unproven full closure")
            roots=all_roots & set(tap.rows)
            require(requested<=roots,"native run skipped required roots")
        require(not reason,"unproven imported E")
        pending={}
        n=0
        native=[]
        for e in sorted(roots):
            i,j=e
            require(i in tap.support and j in tap.support and e in tap.rows,"missing native root")
            if q.channel=="E":
                require(set(range(i,j+1))<=tap.support,"missing interior witness raster")
            row=json.loads(tap.rows[e])
            if q.channel!="E":
                require(row[2]==list(e) and row[1]==[self.clock[i]["pts"],self.clock[j]["pts"]],
                        "foreign projected root")
            else:
                require(set(row)=={"R3","R4"} and all(
                    all(x["indices"]==list(e) and x["pts"]==[self.clock[i]["pts"],self.clock[j]["pts"]]
                        for x in row[pane]) for pane in row),"foreign witness")
            native.append(row)
            raw=wire(row);key=self.key(q.channel,e)
            n+=len(raw)
            require(key not in self.task.task.state,"overlapping native import")
            pending[key]=(raw,sha256(raw).digest(),0)
        if q.channel=="E":
            native=project(dict(evolution=closure.join(self.r,native)),q)
        require(wire(native)==wire(project(expected_doc,q)),"import differential")
        require(n+self.task.task.bytes<=self.task.task.limit,"native import budget")
        if rasters is not None or grays is not None:
            rs,gs=rasters or {},grays or {}
            ncols,nrows=self.visual.size
            require(all(fmt=="bgr24" and i in tap.support and a.dtype.name=="uint8"
                        and a.flags.c_contiguous and a.shape==(nrows,ncols,3)
                        for (fmt,i),a in rs.items()),"foreign native BGR")
            require(all(i in tap.support and a.dtype.name=="uint8" and a.flags.c_contiguous
                        and a.shape==(nrows,ncols) for i,a in gs.items()),"foreign native gray")
            for (_,i),a in rs.items():self.visual.bgr[i]=a
            for i,a in gs.items():self.visual.gray[i]=a
        self.task.guard()
        self.task.task.state.update(pending)
        self.task.task.bytes+=n
        return dict(imported=len(pending),bytes=n,support=len(tap.support),
                    captured=len(tap.rows),competition=len(competition),
                    outside_request_roots=len(roots-requested),
                    bgr=len(self.visual.bgr.map),gray=len(self.visual.gray.map))
    def evaluate(self,q,*,adaptive=False):
        roots,_,fallback=self.task.plan.roots(q)
        missing=self.missing(q.channel,roots)
        use=q
        choice=dict(action="local",reason="incremental control")
        if adaptive and not fallback and roots:
            ci=self.task.plan.pts
            windows={int(self.task.task.clock[i]["seconds"]//30) for i,j in roots}
            if len(windows)==1:
                w=next(iter(windows))
                times=[p for p,row in zip(ci,self.clock) if int(row["seconds"]//30)==w]
                wide=replace(q,start_pts=times[0],end_pts=times[-1])
                whole,_,why=self.task.plan.roots(wide)
                if not why and roots<=whole:
                    choice=self.adviser.explain(self,q,roots,whole,self.visual.bgr)
                    if choice["action"]=="complete_window":
                        use=wide
        self.visual.timing.clear()
        t0=perf_counter_ns()
        result=self.task.query(Criterion((use.start_pts,use.end_pts),use.channel,history=use.channel=="E"))
        elapsed=perf_counter_ns()-t0
        rows=result["rows"]
        if use != q:
            rows=([row for row in rows if row[2]["pts"][0]<=q.end_pts and row[2]["pts"][-1]>=q.start_pts]
                  if q.channel=="E" else
                  [row for row in rows if row[1][0]<=q.end_pts and row[1][-1]>=q.start_pts])
        stats=result["stats"]
        # Pins have no segmented root timer in the local engine. Use measured
        # separate phases when supplied; otherwise the adviser abstains.
        phase=dict(self.visual.timing)
        phase["fixed"]=max(0,elapsed-sum(phase.values()))
        stats["phase_ns"]=phase
        self.adviser.hist.append(dict(channel=q.channel,roots=roots,units=sum(1+j-i for i,j in missing),
                root_ns=phase.get("roots",0),decoder_ns=phase.get("decode",0),
                emitted=stats.get("emitted",0),fixed_ns=phase.get("fixed",0)))
        if len(self.adviser.hist)>2:
            self.adviser.hist.pop(0)
        return rows,stats,choice

    def complete_remaining(self,bounds,channels,*,max_new_roots):
        """Explicit host-authorized completion, not automatic widening of a provider query.

        Same per-channel E closures and projections; a channel is never counted
        as completed merely because another channel used the same ordinals.
        """
        self.task.guard()
        pts=self.task.plan.pts
        lo,hi=bounds
        require(type(lo) is type(hi) is int and pts[0]<=lo<=hi<=pts[-1]
                and type(max_new_roots) is int and max_new_roots>=0
                and channels and len(set(channels))==len(channels)
                and set(channels)<=set(CW),"invalid completion grant")
        qs=[Query(self.grant.source,0,self.meta["time_base"],lo,hi,ch) for ch in channels]
        count=0
        for q in qs:
            roots,_,fallback=self.task.plan.roots(q)
            require(not fallback,"whole-native fallback requires separate authorization")
            count+=len(self.missing(q.channel,roots))
        if count>max_new_roots:
            return dict(status="NOT_COMPUTED",evidence="NOT_OBSERVED",required_new_roots=count)
        report=[]
        for q in qs:
            rows,stat,_=self.evaluate(q)
            report.append(dict(channel=q.channel,rows=rows,new=len(stat.get("new",[])),
                               reused=stat.get("reused",0),not_observed=True))
        self.task.guard()
        return dict(status="MEASURED",evidence="NOT_OBSERVED",required_new_roots=count,
                    results=report)
