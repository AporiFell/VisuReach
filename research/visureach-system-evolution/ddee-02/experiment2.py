"""Reproduce DDEE-02 fixed traces; no Model API, production, or benchmark QA."""
from dataclasses import replace
import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time

from adaptive import ClockLease, State, Tap, seal
from closure import Grant, Query, bind, digest, project, wire
from planner import require
from run import decode_meter, delta, stats

KEYS=("A","B","C","C-raster","C-features","D","D-cold","E")
RESEARCH=Path(__file__).resolve().parent.parent
PINS=json.loads((RESEARCH/"uro-03/academic/videomme_media_hashes.json").read_text())["sha256"]

def schedule(case,clock):
    pts=[d["pts"] for d in clock]
    if case=="u4":
        return [(1501,1502,"E"),(1501,1502,"E"),(800,2200,"E"),(901,902,"R0"),
                (0,3200,"E"),(32700,33800,"E"),(0,33800,"E"),(pts[0],pts[-1],"R3"),
                (pts[0],pts[-1],"E"),(pts[0],pts[-1],"R4"),(pts[0],pts[-1],"R0")]
    if case in ("cfr","vfr"):
        return [(pts[3],pts[13],"E"),(pts[3],pts[13],"E"),(pts[2],pts[14],"E"),
                (pts[1],pts[17],"E"),(pts[0],pts[21],"E"),
                (pts[8],pts[16],"R4"),(pts[25],pts[32],"R3"),
                (pts[0],pts[-1],"E"),(pts[0],pts[-1],"R0"),(pts[0],pts[-1],"R4")]
    # Preserve the full source, including every clock point and full GFTT
    # support; the local reference is only this ordered measurement projection.
    if case=="298":
        ords=[(60,72,"R0"),(60,72,"R0"),(58,83,"R0"),(51,100,"R0"),(60,72,"R3"),
              (51,100,"R4"),(945,965,"R3"),(945,965,"E"),
              (947,970,"E"),(944,979,"E"),(930,1000,"E")]
    else:
        # On longer inputs use a cheap, bounded admission probe only.
        ords=[(24,36,"R0"),(24,36,"R0"),(22,44,"R0")] if case=="381" else [(25,36,"R0")]
    return [(pts[a],pts[b],ch) for a,b,ch in ords]

def trim(pool,cap):
    """Trim retained admission state after native releases its own working set."""
    n=0
    for k,value in list(pool.items())[::-1]:
        if n+value.nbytes+64<=cap:
            n+=value.nbytes+64
        else:
            del pool[k]
    return n

def proof_natural(path,meta,clock):
    # Fixed question, not "did the model infer an event?". Compare the exact
    # delivered native pictures against the claims of identical pixels and
    # sufficient visible change under the explicitly defined criterion.
    from PIL import Image
    import numpy as np
    from chain import LazyCheckpoint, Limits, trace, ask, STOP
    grant=dict(task_id="ddee2-fixed-original",source=meta["sha256"],scope="whole:stream0:v1")
    ids=[60,72]
    refs=[dict(call_id="c1",id=str(i)) for i in ids]
    actions=[ask("grid",2,method="predeclared"),
             dict(inspect=refs,gap="Compare two fixed native images.",expect="Independent original RGB"),
             STOP]
    pixels,seals=[],[]
    with LazyCheckpoint(path,grant,allowed_root=path.parent,enable=["grid","navigation"],
                        addresses=ids,lazy=True,share=False) as cp:
        report=cp.run("Are these two native observations exactly the same visible image?",
                      trace(actions),limits=Limits(context_bytes=12<<20,context_images=2,observations=2),
                      mode="regression")
        row,=report["view"]["history"]
        require(not row["error"] and len(row["receipts"])==2,"natural original delivery failed")
        for i,r,att in zip(ids,row["receipts"],cp.live.attest,strict=True):
            with Image.open(BytesIO(cp.live.image(r))) as im:
                rgb=im.convert("RGB")
            require(rgb.size==(meta["width"],meta["height"]) and
                    sha256(rgb.tobytes()).hexdigest()==r["sha256_rgb"]==att["rgb"] and
                    (r["source"],r["stream"],r["ordinal"],r["pts"],r["time_base"])==
                    (meta["sha256"],0,i,clock[i]["pts"],meta["time_base"]),
                    "wrong independently verified natural source pixels")
            pixels.append(np.asarray(rgb,dtype=np.int16))
            seals.append(digest([meta["sha256"],i,r["pts"],att]))
    legs=len(cp.live.stats()["decoded"])
    diff=np.max(np.abs(pixels[0]-pixels[1]),axis=-1)
    ratio=int(np.count_nonzero(diff>=20))/diff.size
    return dict(observations=2,seals=seals,decoded_legs=legs,
                verdicts=["SUPPORTED" if ratio>=0.1 else "CONTRADICTED",
                          "SUPPORTED" if not np.any(diff) else "CONTRADICTED","UNKNOWN"],
                fraction_channel_delta_at_least_20=ratio,
                answer_scope="fixed pixel predicates only (>=10% pixels changed by >=20; identical RGB; cause unknown)")

def worker(path,case,lane,n,proof,offset=0):
    t0=stats()
    bindings=bind()
    from measurements import tree
    from evidenweft_runtime import index_full_source,relations as rel
    rt=tree()
    t=stats()
    expected={"u4":"2396db6d48ebaa888006f9cb4dd5e1bc5b93da082e47493bd1131fca71c76571",
              "cfr":"9b4676f0936ec2ffe04b85369966b1a26cb3016e7ec20019df421d9277833fdb",
              "vfr":"1e5b962c7b0638d73081fe30f869af57540b6d2aea6540a68437d5734d8ae40d",
              "298":PINS["4ZK-m01XSQ8"],"381":PINS["GWNzRtKzIRA"],"644":PINS["EVBCLAaflaw"]}[case]
    clock_lease=ClockLease(rel,path,expected)
    source,clock=clock_lease.snapshot()
    probe=delta(t)
    require(source["sha256"]==expected,"foreign or unpinned media")
    grant=Grant("ddee2-"+case,source["sha256"],1)
    setup=stats()
    with tempfile.TemporaryDirectory(prefix="ddee2-worker-") as tmp:
        out=Path(tmp)
        meter,decode,logs=decode_meter(out,path)
        with meter:
            if case in ("298","381","644"):
                # Native compute's immutable interface requires these exact
                # fields for the measurement projection. No navigation
                # benchmark, spatial/catalog richness or full-index equivalence.
                require(lane!="A","natural full execution not part of local reference")
                pool=[dict(pts=x["pts"],frame_id=rel.frame_id(expected,i,x["pts"],source["time_base"]),
                           in_catalog=False) for i,x in enumerate(clock)]
                (out/"manifest.json").write_bytes(wire(dict(video_sha256=expected,
                            time_base=source["time_base"],pool=pool)))
                index_mode="measurement-only exact clock manifest"
            else:
                index_full_source(path,out,runtime_root=rt)
                index_mode="native full navigation index"
            index=delta(setup)|decode()
            def native(q=None,tap=None,visual=None):
                require(q is not None or case not in ("298","381","644"),
                        "natural full fallback unavailable in local protocol")
                auth=stats()
                require(seal(path)==expected,"revised source")
                preauth=delta(auth)
                kwargs={} if q is None else dict(source_binding=(source,clock),
                         bounds_pts=[q.start_pts,q.end_pts],enabled=(q.channel,),
                         enabled_evolution_arms=("R3","R4") if q.channel=="E" else None)
                if visual is not None:
                    kwargs.update(shared_rasters=visual[0],shared_grays=visual[1])
                t=stats(); j=len(logs)
                receipt=(tap.run if tap else rel.compute_relations)(path,out,runtime_root=rt,**kwargs)
                t2=stats()
                doc=json.loads(gzip.decompress((out/"measurements.json.gz").read_bytes()))
                result=delta(t)|decode(j)|dict(readback=delta(t2),
                            emitted=receipt["raster_emitted_by_decoder"],
                            witnesses=receipt["stage_counts"].get("E_tracking_pair_calls",0),
                            published_roots=receipt["unique_comparison_roots"],
                            phase_ns=dict(tap.timing) if tap else {})
                if tap:
                    result["support_count"]=len(tap.support)
                    if tap.cost:
                        x=sorted(v for i,j,v in tap.cost)
                        result["root_cost_ns"]=dict(low=x[0],median=int(median(x)),high=x[-1],
                                                  count=len(x),sum=sum(x))
                auth=stats()
                require(seal(path)==expected,"revised source")
                result.update(source_pre=preauth,source_post=delta(auth))
                return doc,result
            ids=[60,72] if case=="298" else [0,8]
            candidate={"mode":"predeclared addresses; not retrieval performance",
                       "count":len(ids),"t_s":time.monotonic()-t0["wall"]}
            full=None
            if lane=="A":full,setup_metrics=native()
            else: setup_metrics={}
            state=None;handoff=None;tap=None;evidence=None;retained=None
            visualmode={"C":"rows","C-raster":"warm","C-features":"features","D":"warm","D-cold":"warm","E":"warm"}.get(lane)
            def init_state():
                t=stats()
                obj=State(path,source,clock,grant,lambda:native()[0],visualmode,
                          clock_lease=None if lane=="D-cold" else clock_lease)
                setup_metrics["incremental_setup"]=delta(t)
                return obj
            rows=[]
            if lane.startswith("C"):
                state=init_state()
            timeline=schedule(case,clock)[offset:]
            if n:timeline=timeline[:n]
            require(bool(timeline) and (not proof or offset==0),"unsupported frozen trace")
            try:
                for k,(lo,hi,ch) in enumerate(timeline):
                    q=Query(expected,0,source["time_base"],lo,hi,ch)
                    first=stats()
                    start_decode=len(logs)
                    mode="none"
                    if lane=="A":
                        data=project(full,q)
                        meta={"mode":"projection"}
                    elif lane=="B" or (lane in ("D","D-cold","E") and k==0):
                        # Exact same original function; instrumented copy for
                        # phase attribution and optional post-root capture.
                        t=stats()
                        tap=Tap(rel,capture=lane!="B",grant=grant)
                        tap_setup=delta(t)
                        retained=({}, {}) if tap.capture else None
                        doc,m=native(q,tap=tap,visual=retained)
                        if retained is not None:
                            m["native_retained_bytes"]=[trim(retained[0],64<<20),trim(retained[1],24<<20)]
                            m["native_export_truncated"]=tap.truncated
                        data=project(doc,q)
                        meta=dict(m,mode="native-scoped",tap_setup=tap_setup)
                    else:
                        if state is None:
                            state=init_state()  # no incremental setup before the first native response
                            t=stats()
                            prior=Query(expected,0,source["time_base"],*timeline[0])
                            try:
                                imported=state.take(prior,tap,doc,*retained)
                            except (ValueError,MemoryError) as exc:
                                # Burn this session, never recompute inside a partly
                                # admitted state or publish mismatched candidates.
                                state.close()
                                state=init_state()
                                imported=dict(imported=0,status="no_compatible_handoff",reason=str(exc))
                            handoff=dict(imported,cost=delta(t))
                            doc=None
                            tap=None
                            retained=None
                        data,done,decision=state.evaluate(q,adaptive=lane=="E")
                        meta=dict(mode="incremental",new=len(done.get("new",[])),
                                  reused=done.get("reused",0),roots=len(done.get("roots",[])),
                                  outside=sum(not lo<=clock[i]["pts"]<=hi for i in done.get("support",[])),
                                  emitted=done.get("emitted",0),phase_ns=done["phase_ns"],
                                  state_bytes=done.get("state_bytes",0),visual=state.visual.snapshot(),
                                  fallback=done["status"]=="FULL_FALLBACK",reason=decision)
                    findings=(len(data) if ch=="E" else
                              sum(len(x[-1]["measurements"] if ch=="R0" else x[-1]) for x in data))
                    now=delta(first)|decode(start_decode)
                    rows.append(dict(q=[lo,hi,ch],digest=digest(data),n=len(data),findings=findings,
                                     status="MEASURED" if findings else "NOT_FOUND",
                                     evidence_status="NOT_OBSERVED",actual=meta,cost=now,
                                     t_s=time.monotonic()-t0["wall"]))
                    if k==0 and proof:
                        p0=stats()
                        if case=="u4":
                            from importlib.util import spec_from_file_location,module_from_spec
                            proof_file=RESEARCH/"demand-relationships/evidence.py"
                            require(seal(proof_file)=="c232eed9145d52c9387b564bd054861683f9ba68998e57f807310f05631325f0",
                                    "unexpected fixed original verifier")
                            spec=spec_from_file_location("native_fixed_original",proof_file)
                            module=module_from_spec(spec);spec.loader.exec_module(module)
                            e=module.proof(path,expected,ids)
                            require(e["verdicts"]==["SUPPORTED","CONTRADICTED","UNKNOWN"],"fixed predicate failed")
                        elif case=="298":
                            e=proof_natural(path,source,clock)
                        else:raise ValueError("no declared original predicate")
                        evidence=dict(e,cost=delta(p0),t_s=time.monotonic()-t0["wall"])
            finally:
                if state:state.close()
            return dict(case=case,lane=lane,bindings=bindings,source=source,
                        rows=rows,probe=probe,index=index,index_mode=index_mode,
                        setup=setup_metrics,handoff=handoff,total=delta(t0)|decode(),
                        candidate=candidate,evidence=evidence,live_agent="BLOCKED",
                        time_to_answer=None)

def monitor(path,case,lane,n,proof,seconds,offset=0):
    import psutil
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ddee2-arm-") as tmp:
        out=Path(tmp)
        with (out/"stdout").open("wb") as a,(out/"stderr").open("wb") as b:
            args=[sys.executable,"-B",__file__,"worker",case,str(path),"--lanes",lane,"--queries",str(n),"--offset",str(offset)]
            if proof:args.append("--proof")
            p=subprocess.Popen(args,stdout=a,stderr=b,start_new_session=True)
            proc=psutil.Process(p.pid)
            rss=pss=samples=0
            while p.poll() is None:
                samples+=1
                r=s=0
                try:
                    for z in [proc]+proc.children(recursive=True):
                        try:
                            m=z.memory_full_info();r+=m.rss;s+=m.pss
                        except (OSError,psutil.Error):pass
                except (OSError,psutil.Error):pass
                rss,pss=max(rss,r),max(pss,s)
                if time.monotonic()-start>seconds or rss>2<<30:
                    import signal
                    os.killpg(p.pid,signal.SIGKILL)
                    p.wait()
                    raise TimeoutError("worker wall or memory budget")
                time.sleep(.075)
        require(p.returncode==0,(out/"stderr").read_text()[-4000:])
        result=json.loads((out/"stdout").read_text())
        result["sampled"]=dict(wall=time.monotonic()-start,rss=rss,pss=pss,samples=samples)
        return result

def matrix(path,case,lanes,n,proof,seconds,repeat,output,offset=0):
    ref=None
    with output.open("x") as out:
        for i in range(repeat):
            for lane in lanes[::(-1 if i%2 else 1)]:
                result=monitor(path,case,lane,n,proof,seconds,offset)
                e=result["evidence"]
                key=([r["digest"] for r in result["rows"]],e and [e["seals"],e["verdicts"]])
                if ref is None:ref=key
                same=ref==key
                out.write(wire(dict(result,repeat=i,exact=same)).decode()+"\n")
                out.flush()
                print(case,i,lane,round(result["sampled"]["wall"],3),same,file=sys.stderr,flush=True)
                require(same,"projection or evidence mismatch")

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=("worker","matrix"))
    ap.add_argument("case",choices=("u4","cfr","vfr","298","381","644"))
    ap.add_argument("source",type=Path)
    ap.add_argument("--lanes",default="A,B,C,C-raster,C-features,D,E")
    ap.add_argument("--queries",type=int,default=0,help="zero means entire frozen trajectory")
    ap.add_argument("--offset",type=int,default=0,
                    help="skip fixed prefix (for a separate no-proof natural E comparator)")
    ap.add_argument("--proof",action="store_true")
    ap.add_argument("--repeat",type=int,default=1)
    ap.add_argument("--deadline",type=int,default=120)
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    require(0<=a.queries<=32 and 0<=a.offset<=32,"query cap")
    lanes=a.lanes.split(",")
    require(set(lanes)<=set(KEYS) and len(lanes)==len(set(lanes)),"bad lanes")
    if a.mode=="worker":
        lane,=lanes
        print(wire(worker(a.source.resolve(),a.case,lane,a.queries,a.proof,a.offset)).decode())
    else:
        require(a.out and a.repeat in (1,2,3) and 1<=a.deadline<=240,"bounded study only")
        matrix(a.source.resolve(),a.case,lanes,a.queries,a.proof,a.deadline,a.repeat,a.out,a.offset)
