"""URO-05 instrumentation of the immutable URO-04 request; Linux research entry point."""
import argparse
import collections
import functools
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, ExitStack
from hashlib import file_digest, sha256
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
RESEARCH=Path(os.environ.get("URO5_RESEARCH", HERE.parents[1])).resolve()
sys.path[:0]=[str(RESEARCH/"uro-04/relations"),str(RESEARCH/"long-video/full"),str(HERE.parent/"agent")]
# psutil is intentionally confined to the supervisor and the old FFREPORT harness.
import psutil

REQ="835798a4bba79c277ffcf3e1da576e5fda24b57cd24c074346eed4e710e0c132"
PAGED="0c98dfe0f60091d35c71a4c4d7c1bb38d7b5b507926f0139b7281f648073c50e"
CHECKPOINT="28837c6b94830769b3a1039c1094d6a8d756938cadbd63c70bb5c3c8147ffab4"

def raw_cost():
    s=resource.getrusage(resource.RUSAGE_SELF); c=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(),s.ru_utime,s.ru_stime,c.ru_utime,c.ru_stime

FIELDS=("wall","self_user","self_sys","children_user","children_sys")

def diff(a,b=None):
    return dict(zip(FIELDS,(y-x for x,y in zip(a,raw_cost() if b is None else b))))

def change(src,old,new):
    if src.count(old)!=1:
        raise ValueError(f"pinned anchor mismatch: {old[:100]}")
    return src.replace(old,new)

def checked(path,digest):
    b=path.read_bytes()
    if sha256(b).hexdigest()!=digest:
        raise ValueError(f"unpinned input {path.name}")
    return b.decode()

class Phases:
    def __init__(self):
        self.tables={}
        self.depth=[]
        self.events=[]
        self.files={}
        self.memory={}
        self.native_calls=collections.defaultdict(lambda: [0,0])
        self.local=threading.local()
        self.waited=collections.defaultdict(lambda: dict(count=0,user=0.,sys=0.,peak_child_rss_kib=0))
    def snapshot(self):
        p=Path("profile.tmp")
        p.write_text(json.dumps(dict(timers=self.tables,events=self.events,files=self.files,waited=self.waited,memory=self.memory,native_calls=self.native_calls)))
        p.replace("profile.json")
    def mark(self,key):
        Path("subphase.tmp").write_text(key)
        Path("subphase.tmp").replace("subphase")
    def mem(self):
        roll=Path("/proc/self/smaps_rollup")
        vals={}
        for row in roll.read_text().splitlines()[1:]:
            k,v,*_=row.split()
            if k.rstrip(":") in ("Rss","Pss","Pss_Anon","Pss_File","Shared_Clean","Shared_Dirty",
                                  "Private_Clean","Private_Dirty","Swap","SwapPss"):
                vals[k.rstrip(":")]=int(v)*1024
        vals["self_hwm_kib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return vals
    @contextmanager
    def section(self,key, outer=True):
        if outer:
            self.mark(key); self.depth.append(key)
        inspect_mem=outer and (key.startswith(("dispatch:","artifact_stream:")) or key in
                  ("routes_parse","json_write","gzip_write","artifact_raw:routes.json","gzip_read_hash"))
        if inspect_mem:
            self.memory.setdefault(key,[]).append([self.mem()])
        t=raw_cost()
        try:
            yield
        finally:
            d=diff(t)
            row=self.tables.setdefault(key,dict(count=0,**{k:0. for k in d}))
            row["count"]+=1
            for k,v in d.items(): row[k]+=v
            if inspect_mem:
                self.memory[key][-1].append(self.mem())
            if outer:
                self.events.append(dict(stage=key,**d))
                self.depth.pop()
                self.mark(self.depth[-1] if self.depth else "outside")
                self.snapshot()
    def wrap(self, fn, key, outer=False, file=False):
        @functools.wraps(fn)
        def f(*a,**kw):
            with self.section(key,outer):
                r=fn(*a,**kw)
                if file:
                    self.files[Path(a[0]).name]=Path(a[0]).stat().st_size
                return r
        return f
    def builtin(self, func, key):
        @functools.wraps(func)
        def measure(*a,**kw):
            if getattr(self.local,"native",False):
                return func(*a,**kw)
            self.local.native=True
            t=time.thread_time_ns()
            try:
                return func(*a,**kw)
            finally:
                elapsed=time.thread_time_ns()-t
                self.local.native=False
                stage=self.depth[0] if self.depth else "outside"
                row=self.native_calls[stage+":"+key]
                row[0]+=1
                row[1]+=elapsed
        return measure
    def wait(self, pid, flags, cmd):
        p,status,usage=os.wait4(pid,flags)
        if p==pid:
            key=Path(str(cmd[0] if isinstance(cmd,(tuple,list)) else cmd)).name
            row=self.waited[key]
            row["count"]+=1
            row["user"]+=usage.ru_utime
            row["sys"]+=usage.ru_stime
            row["peak_child_rss_kib"]=max(row["peak_child_rss_kib"],usage.ru_maxrss)
        return p,status

def child(packet, variant):
    import chain, request, study, paged
    import measurements
    import checkpoint
    from seek.route import Demand
    from audit_stream import scoped_digest
    import inspect
    p=Phases()
    src=checked(Path(request.__file__),REQ)
    checked(Path(paged.__file__),PAGED)
    checked(Path(checkpoint.__file__),CHECKPOINT)
    def relation_load(path):
        if Path(path).name=="routes.json":
            with p.section("routes_parse"):
                return load(path)
        return load(path)
    load=measurements.load
    cp_artifact=chain.LazyCheckpoint.artifact
    def artifact(cp,cid,name):
        return p.wrap(cp_artifact,"artifact_raw:"+name,True)(cp,cid,name)
    def stream(cp,cid,name):
        with p.section("artifact_stream:"+name):
            row, digest, plain_n=scoped_digest(cp,cid,name)
            p.files["decompressed:"+name]=plain_n
            return row, digest
    def extract_gzip(gz,algorithm):
        with p.section("gzip_read_hash"):
            return file_digest(gz,algorithm)
    def normalize(doc):
        with p.section("normalize_small",True):
            return study.wire(doc)
    src=change(src,"                raw=cp.artifact(cid,f)", """                if stream_enabled and f in ('routes.json','measurements.json.gz'):
                    native_files[cid+'/'+f], checks[cid+'/'+f] = stream(cp,cid,f)
                    continue
                raw=cp.artifact(cid,f)""")
    src=change(src,"                    from hashlib import file_digest\n","")
    src=change(src,"checks[cid+'/'+f]=file_digest(stream,'sha256').hexdigest()",
               "checks[cid+'/'+f]=extract_gzip(stream,'sha256').hexdigest()")
    # Local name 'stream' also appears in the stock function, so use a distinct global.
    src=change(src,"checks[cid+'/'+f] = stream(cp,cid,f)","checks[cid+'/'+f] = stream_digest(cp,cid,f)")
    src=change(src,"raw=wire(doc).replace","raw=normalize(doc).replace")
    start=src.index("            if label=='relations'")
    end=src.index("            stages.append",start)
    src=src[:start]+"            with section('dispatch:'+label):\n"+''.join("    "+line for line in src[start:end].splitlines(keepends=True))+src[end:]
    ns=dict(vars(request),section=p.section,normalize=normalize,stream_digest=stream,extract_gzip=extract_gzip,stream_enabled=variant in ("stream","joint"))
    exec(compile(src,str(request.__file__),"exec"),ns)
    exe=ns["integrated"]
    old_build=paged.build
    def built(fn,expected,pages,extra=None):
        if expected==paged.SPA:
            r=old_build(fn,expected,pages,extra)
            return r if variant in ("state","joint") else p.wrap(r,"paired_spatial",True)
        wrappers={}
        for name,label,outer in (
            ("comparison_plan","pair_plan",True),("source_tracks","source_tracks",False),
            ("describe_groups","groups",False),("reference_model","reference_fit",False),
            ("relation_rows","relationship_rows",False),("fit_point_support","R0_geometry",False),
            ("witness_pair","E_witness_tracking",False),("build_evolution","E_build_arm",True),
            ("link_observation","route_serialize_links",False),
            ("_dump_json","json_write",True),("_dump_gzip","gzip_write",True)):
            f=(extra or {}).get(name,fn.__globals__[name])
            wrappers[name]=p.wrap(f,label,outer,name.startswith("_dump"))
        r=old_build(fn,expected,pages,dict(wrappers,**(extra or {})))
        # Outer boundaries are generated in the pinned URO-04 adapter. They
        # do not alter pair order or rerun any computation.
        save=pages.save
        def save_hook(key):
            ret=save(key)
            if key in {"decode","decoded","pairs","evolution","spatial","routes","returned"}:
                p.mark("relation_"+key); p.snapshot()
            return ret
        pages.save=save_hook
        return p.wrap(r,"native_relationships",True)
    original_poll=subprocess.Popen._internal_poll
    def tries(x,flags):
        try:return p.wait(x.pid,flags,x.args)
        except ChildProcessError:return x.pid,0
    def polls(x,*a,**kw):
        return original_poll(x,*a,_waitpid=lambda pid,flags:p.wait(pid,flags,x.args),**kw)
    original_tool=Demand._tool
    def mcp_tool(self,name,**kwargs):
        if name in ("delivery_request","claim_verify"):
            tag="original_delivery" if name=="delivery_request" else "independent_verify"
            with p.section(tag):
                return original_tool(self,name,**kwargs)
        return original_tool(self,name,**kwargs)
    with ExitStack() as stack:
        if variant in ("state","joint"):
            from lifecycle import activate
            pipeline=stack.enter_context(activate())
            # Agent adapter owns measurement load/build when active. Preserve
            # its changes and instrument the host request, not a second parser.
        else:
            stack.enter_context(patch.object(measurements,"load",relation_load))
            stack.enter_context(patch.object(paged,"build",built))
        if os.environ.get("URO5_NATIVE_CALL_TIMERS","1" if packet["n"]<=1156 else "0")=="1":
            # These are outer API self-thread intervals, not all native
            # work and not exclusive C execution inside NumPy dispatch.
            import cv2
            import numpy as np
            for mod,names in (
                (cv2,"calcOpticalFlowPyrLK cvtColor phaseCorrelate resize matchTemplate goodFeaturesToTrack estimateAffinePartial2D warpAffine Canny Sobel GaussianBlur connectedComponentsWithStats remap dilate morphologyEx calcHist filter2D"),
                (np,"median percentile mean std nonzero count_nonzero sort argsort"),
                (np.linalg,"norm svd lstsq solve")):
                for name in names.split():
                    fn=getattr(mod,name)
                    stack.enter_context(patch.object(mod,name,p.builtin(fn,mod.__name__+"."+name)))
        stack.enter_context(patch.object(chain.LazyCheckpoint,"artifact",artifact))
        stack.enter_context(patch.object(subprocess.Popen,"_try_wait",tries))
        stack.enter_context(patch.object(subprocess.Popen,"_internal_poll",polls))
        stack.enter_context(patch.object(Demand,"_tool",mcp_tool))
        chain.integrated=exe
        t=raw_cost()
        try:
            out=study.worker(packet)
        finally:
            p.snapshot()
        out["worker_rusage"]=diff(t)
        if variant in ("state","joint"): out["lifecycle"]=pipeline if isinstance(pipeline,dict) else {}
    return out

def optional_json(p):
    return json.loads(p.read_bytes()) if p.exists() else None

def supervisor(packet,variant,deadline,cpu,period):
    src=Path(packet["path"])
    with src.open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=packet["digest"]: raise ValueError("source changed")
    with tempfile.TemporaryDirectory() as folder:
        w=Path(folder)
        load=os.getloadavg()
        start=raw_cost()
        cause=None; stages={}; total={}; pid_max={}; next_pss=0.; samples=0
        env=dict(os.environ,TMPDIR=folder,FFREPORT="",URO5_RESEARCH=str(RESEARCH),PYTHONHASHSEED="0")
        with (w/"out").open("wb") as o,(w/"err").open("wb") as e:
            p=subprocess.Popen(["taskset","-c",cpu,sys.executable,"-B",__file__,"--child",json.dumps(packet),variant],
                               cwd=folder,env=env,stdout=o,stderr=e,start_new_session=True)
            head=psutil.Process(p.pid)
            while p.poll() is None:
                now=time.monotonic()
                stage=(w/"stage").read_text() if (w/"stage").exists() else "start"
                sub=(w/"subphase").read_text() if (w/"subphase").exists() else ""
                tag=stage+":"+sub if sub and sub!="outside" else stage
                full=now>=next_pss
                if full: next_pss=now+0.75
                rs=ps=us=0; missing=False; procs=[]
                try:
                    for proc in [head]+head.children(recursive=True):
                        try:
                            with proc.oneshot():
                                name=proc.name()
                                mi=proc.memory_full_info() if full else proc.memory_info()
                                io=proc.io_counters()
                                ct=proc.cpu_times()
                                row=dict(pid=proc.pid,name=name,rss=mi.rss,pss=getattr(mi,"pss",None),
                                         uss=getattr(mi,"uss",None),user=ct.user,sys=ct.system,
                                         rchar=io.read_chars,wchar=io.write_chars,
                                         read=io.read_bytes,write=io.write_bytes,threads=proc.num_threads())
                            prev=pid_max.get(proc.pid)
                            if prev is None:
                                prev=pid_max[proc.pid]=dict(name=name,rss=0,pss=0,uss=0,user=0,sys=0,rchar=0,wchar=0,read=0,write=0,threads=0)
                            for k,v in row.items():
                                if k in prev and k!="name" and v is not None: prev[k]=max(prev[k],v)
                            rs+=row["rss"]; ps+=row["pss"] or 0; us+=row["uss"] or 0
                            procs.append(row)
                        except (psutil.Error,OSError): missing=True
                except psutil.Error: missing=True
                samples+=1
                rec=dict(rss=rs,pss=ps if full and not missing else None,uss=us if full and not missing else None,procs=procs)
                for table in (total,stages.setdefault(tag,{})):
                    for k in ("rss","pss","uss"):
                        if rec[k] is not None and rec[k]>(table.get(k) or {}).get(k,0):
                            table[k]=rec
                if rs>3400*2**20 or now-start[0]>deadline:
                    cause="rss" if rs>3400*2**20 else "wall"
                    try:os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    p.wait()
                    break
                time.sleep(period)
        c=diff(start)
        phase=(w/"stage").read_text() if (w/"stage").exists() else None
        status="stopped" if cause else "failed" if p.returncode else "complete"
        if status=="failed":
            print((w/"err").read_text(errors="replace")[-4000:],file=sys.stderr)
        result=dict(variant=variant,status=status,cause=cause,deadline=deadline,input_sha=packet["digest"],frames=packet["n"],
                    stage=phase,supervisor=c,sample_period_s=period,pss_period_s=.75,number_samples=samples,
                    load_at_start=load,worker_affinity=cpu,sampler_affinity=sorted(os.sched_getaffinity(0)),
                    peaks=total,phase_peaks=stages,pid_max=list(pid_max.values()),profile=optional_json(w/"profile.json"),
                    pages=optional_json(w/"pages.json"),completed_stages=optional_json(w/"stages.json"))
        if status=="complete":
            result["request"]=optional_json(w/"out")
        else:
            result["verified_before_audit"]=optional_json(w/"checked.json")
        return result

def main():
    if sys.argv[1]=="--child":
        print(json.dumps(child(json.loads(sys.argv[2]),sys.argv[3]),allow_nan=False))
        return
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("media",type=Path); p.add_argument("out",type=Path)
    p.add_argument("--mode",choices=["profile","stream","state","joint"],default="profile")
    p.add_argument("--seconds",type=int,default=600)
    p.add_argument("--cpu",default="5-6")
    p.add_argument("--period",type=float,default=.12)
    a=p.parse_args()
    from chain import prepare
    from study import wire
    packet=dict(mode="window-native-hash",**prepare(a.media.resolve()))
    result=supervisor(packet,a.mode,a.seconds,a.cpu,a.period)
    with a.out.open("xb") as f:f.write(wire(result)+b"\n")
    print(a.mode,result["status"],round(result["supervisor"]["wall"],3),result["stage"])

if __name__=="__main__":main()
