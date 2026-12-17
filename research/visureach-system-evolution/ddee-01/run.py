"""Fixed trajectories; separate process per arm, unchanged native relation computations."""
import argparse
import gzip
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from closure import Grant, Query, bind, digest, project, wire
from compare import SCHEDULE
from executor import Criterion, Demand, require
from fixtures import render

def stats():
    cpu=sum(getattr(resource.getrusage(k),a) for k in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)
            for a in ("ru_utime","ru_stime"))
    return dict(wall=time.monotonic(),cpu=cpu,**{k:int(v) for k,v in
        (s.split(":") for s in Path("/proc/self/io").read_text().splitlines())})

def delta(t):
    return {k:v-t[k] for k,v in stats().items()}

def schedule(mode, pts):
    if mode=="u4":
        return [*SCHEDULE,(0,32200,"E"),(0,32200,"E"),
                (pts[0],pts[-1],"E"),(pts[0],pts[-1],"R4"),
                (pts[0],pts[-1],"R0"),(pts[0],pts[-1],"R1"),(pts[0],pts[-1],"R3")]
    cut=lambda j:pts[j]+1
    return [(cut(6),cut(6),"E"),(pts[4],pts[12],"E"),(pts[3],pts[15],"E"),
            (pts[4],pts[12],"E"),(pts[13],pts[21],"E"),(pts[13],pts[21],"R3"),
            (cut(13),cut(13),"R0"),(cut(13),cut(13),"R1"),
            (pts[4],pts[18],"R4"),(pts[0],pts[-1],"E"),
            (pts[0],pts[-1],"R4"),(pts[0],pts[-1],"R3"),
            (pts[0],pts[-1],"R0"),(pts[0],pts[-1],"R1")]

def decode_meter(work, source):
    logs=[]
    start=subprocess.Popen.__init__
    # Track only real FFmpeg source-open legs, independently from algorithm
    # emitted counters. Logs are never stored as deliverables.
    def instrument(self,args,*rest,**kwargs):
        if isinstance(args,(list,tuple)) and Path(args[0]).name=="ffmpeg" and "-i" in args:
            ins=[str(args[i+1]) for i,x in enumerate(args[:-1]) if x=="-i"]
            if str(source) in ins:
                logfile=work/f"decode-{len(logs)}.log"
                logs.append(logfile)
                kwargs["env"]=dict(kwargs.get("env") or os.environ,FFREPORT=f"file={logfile}:level=40")
        return start(self,args,*rest,**kwargs)
    def summarize(first=0):
        decoded=emitted=0
        missing=0
        for log in logs[first:]:
            raw=log.read_text() if log.exists() else ""
            d=re.search(r"Input stream #0:0 \(video\): \d+ packets read .*?; (\d+) frames decoded; (\d+) decode errors",raw)
            e=re.search(r"Output stream #0:\d+ \(video\): (\d+) frames encoded",raw)
            if d is None or e is None:
                missing+=1
            else:
                require(int(d[2])==0,"decoder errors")
                decoded+=int(d[1])
                emitted+=int(e[1])
        return dict(decoder_start=len(logs)-first,decoder_log_missing=missing,
                    decoded_confirmed=decoded,emitted_confirmed=emitted)
    return patch.object(subprocess.Popen,"__init__",instrument),summarize,logs

def execute(path, case, lane, proof_enabled):
    from measurements import tree
    from evidenweft_runtime import index_full_source, relations as r
    t0=stats()
    binding=bind()
    bindings_time=delta(t0)
    t=stats()
    rt=tree()
    meta,clock=r.probe_source(path)
    pts=[x["pts"] for x in clock]
    grant=Grant("fixed-"+case,meta["sha256"],1)
    probes=delta(t)
    with tempfile.TemporaryDirectory(prefix="ddee-worker-") as tmp:
        out=Path(tmp)
        track,decode,logs=decode_meter(out,path)
        # Count FFREPORT extra log bytes separately. Native and demand run in
        # identical diagnostic configuration, not an uninstrumented speed claim.
        with track:
            t=stats()
            index_full_source(path,out,runtime_root=rt)
            common=delta(t)|decode()
            def native(**kwargs):
                receipt=r.compute_relations(path,out,runtime_root=rt,**kwargs)
                return json.loads(gzip.decompress((out/"measurements.json.gz").read_bytes())),receipt
            first=t=stats()
            j=len(logs)
            full,full_count=native() if lane=="A" else (None,None)
            setup=delta(t)|decode(j)
            t=stats()
            session=Demand(path,meta,clock,grant,lambda g:g==grant, lambda:native()[0],
                           threshold=None if lane!="C-sweep" else __import__("fractions").Fraction(4,5)) if lane in ("C","C-sweep") else None
            if session:
                setup["session"]=delta(t)
            # Common fixed candidate protocol: two predeclared original endpoints.
            # Do not describe this as task-driven localization.
            t=stats()
            ordinals=[0,8]
            addresses=[dict(source=meta["sha256"], stream=0,ordinal=i, pts=pts[i],
                            time_base=meta["time_base"]) for i in ordinals]
            candidate_time=delta(t)
            candidate_time["since_start_s"]=time.monotonic()-t0["wall"]
            rows=[]
            proof=None
            try:
                for k,(lo,hi,ch) in enumerate(schedule(case,pts)):
                    query=Query(grant.source,0,meta["time_base"],lo,hi,ch)
                    j=len(logs)
                    t=stats()
                    if lane=="A":
                        v=project(full,query)
                        metrics={}
                    elif lane=="B":
                        b,receipt=native(source_binding=(meta,clock),
                                         bounds_pts=[lo,hi],enabled=(ch,),
                                         enabled_evolution_arms=("R3","R4") if ch=="E" else None)
                        metrics=dict(emitted=receipt["raster_emitted_by_decoder"],
                                     published_roots=receipt["unique_comparison_roots"],
                                     supporting_rasters=receipt["raster_count"],
                                     witness_pairs=receipt["stage_counts"].get("E_tracking_pair_calls",0))
                        v=project(b,query)
                    else:
                        got=session.query(Criterion((lo,hi),ch,history=ch=="E",
                                                    competitors=("appearance","change")))
                        v=got["rows"]
                        report=got["stats"]
                        metrics=dict(emitted=report.get("emitted",0), roots=len(report.get("roots",[])),
                                     new=len(report.get("new",[])), reused=report.get("reused",0),
                                     competitors=len(report.get("competition",[])),
                                     support=len(report.get("support",[])),
                                     outside=sum(not lo<=pts[i]<=hi for i in report.get("support",[])),
                                     state_bytes=report.get("state_bytes",0), fallback=report["status"]=="FULL_FALLBACK",
                                     sweep=got["sweep"])
                    cost=delta(t)|decode(j)
                    rows.append(dict(q=[lo,hi,ch],n=len(v),digest=digest(v),metrics=metrics,cost=cost,
                                     since_start_s=time.monotonic()-t0["wall"]))
                    if k==0 and proof_enabled:
                        # The pinned product check obtains and independently
                        # compares original RGB crops. The predicate is fixed,
                        # not model or no-view verification.
                        from importlib.util import spec_from_file_location, module_from_spec
                        spec=spec_from_file_location("ddee_native_proof",Path(__file__).resolve().parent.parent/
                                                     "demand-relationships/evidence.py")
                        module=module_from_spec(spec)
                        spec.loader.exec_module(module)
                        original_check=module.proof
                        t=stats()
                        data=original_check(path,grant.source,ordinals)
                        with path.open("rb") as src:
                            require(file_digest(src,"sha256").hexdigest()==grant.source,"source changed")
                        proof=dict(data,cost=delta(t),since_start_s=time.monotonic()-t0["wall"],
                                   supports_fixed_visual_claim=data["verdicts"]==["SUPPORTED","CONTRADICTED","UNKNOWN"])
                        require(proof["supports_fixed_visual_claim"],"insufficient evidence")
                if session and lane=="C":
                    before=len(session.task.state)
                    bad=session.query(Criterion((pts[0],pts[-1]),"R4",object_hint="A",roi=(80,65,26,26)))
                    require(bad["status"]=="UNKNOWN" and len(session.task.state)==before,
                            "unverified object support")
            finally:
                if session: session.close()
            total=delta(t0)|decode()
            total.update(report_log_bytes=sum(p.stat().st_size for p in logs if p.exists()),
                         process_hwm_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                         child_hwm_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
            return dict(case=case,lane=lane,meta=meta,bindings=binding,bind_cost=bindings_time,
                        source_probe=probes, common_index=common,setup=setup,
                        full={k:full_count[k] for k in ("unique_comparison_roots","evolution_records",
                              "raster_emitted_by_decoder")} if full_count else None,
                        candidate_time=candidate_time,candidate_addresses=addresses,rows=rows,proof=proof,total=total,
                        live_agent="BLOCKED", time_to_complete_answer=None)

def monitor(media,case,lane,proof,private):
    import psutil
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ddee-arm-",dir=private) as scratch:
        path=Path(scratch)
        with (path/"stdout").open("wb") as stdout,(path/"stderr").open("wb") as stderr:
            cmd=[sys.executable,"-B",__file__,"worker",str(media),case,lane]
            if proof: cmd+=["--proof"]
            p=subprocess.Popen(cmd,env=dict(os.environ,TMPDIR=scratch),stdout=stdout,stderr=stderr)
            proc=psutil.Process(p.pid)
            rss=pss=samples=0
            while p.poll() is None:
                samples+=1
                a=b=0
                try:
                    for child in [proc]+proc.children(recursive=True):
                        try:
                            m=child.memory_full_info()
                            a+=m.rss;b+=m.pss
                        except (psutil.Error, OSError):
                            pass
                except (psutil.Error,OSError):
                    pass
                rss,pss=max(rss,a),max(pss,b)
                time.sleep(.075)
        require(p.returncode==0,(path/"stderr").read_text()[-3000:])
        result=json.loads((path/"stdout").read_text())
        result["sampled"]=dict(wall=time.monotonic()-start,tree_rss_bytes=rss,
                               tree_pss_bytes=pss,samples=samples)
        return result

def matrix(case,private,output,repeat,proof):
    filename="control" if case=="u4" else case
    media=(private/(filename+".mkv")).resolve()
    if not media.exists(): render(media,case)
    lanes=["A","B","C","C-sweep"]
    target=None
    with output.open("x") as out:
        for rep in range(repeat):
            for lane in lanes[::(-1 if rep%2 else 1)]:
                result=monitor(media,case,lane,proof,private)
                output_key=[(x["q"],x["digest"]) for x in result["rows"]]
                if result["proof"]:
                    output_key.append((result["proof"]["seals"],result["proof"]["verdicts"]))
                target=output_key if target is None else target
                same=output_key==target
                out.write(wire(dict(result,repeat=rep,exact=same)).decode()+"\n")
                out.flush()
                print(case,rep,lane,round(result["sampled"]["wall"],3),same,file=sys.stderr,flush=True)
                require(same,"ordered measurement or evidence differential failed")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="op",required=True)
    w=sub.add_parser("worker")
    w.add_argument("source",type=Path)
    for a in (w, m:=sub.add_parser("matrix")):
        a.add_argument("case",choices=("u4","cfr","vfr"))
        a.add_argument("--proof",action="store_true")
    w.add_argument("lane",choices=("A","B","C","C-sweep"))
    m.add_argument("private",type=Path)
    m.add_argument("output",type=Path)
    m.add_argument("--repeat",type=int,default=1)
    args=p.parse_args()
    # Runtime roots and the canary's source bytes are pinned in env.sh and fixture.
    bind()
    if args.op=="worker":
        print(wire(execute(args.source.resolve(),args.case,args.lane,args.proof)).decode())
    else:
        require(args.repeat in (1,2,3) and (not args.proof or args.case=="u4"),"unsupported study plan")
        matrix(args.case,args.private.resolve(),args.output,args.repeat,args.proof)
