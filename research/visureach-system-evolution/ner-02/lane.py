"""NER-02 stock-root audit and same-work R1/R3/R4 candidate comparison.
No material acquisition or evidence issuance. Keep private run logs private.
"""
import argparse
from contextlib import nullcontext
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
import inspect
import json
import os
from copy import deepcopy
from pathlib import Path
import time

from attribute import Meter, install, fs_snapshot
import screen
import witness
import sift

HERE=Path(__file__).resolve().parent
PIN={
    "298":("4ZK-m01XSQ8.mp4","70eceac669f198c10a4b7da216ed2fdb58c0bfe5a39a2a7bd56207e91b5d3fc6",3818),
    "381":("GWNzRtKzIRA.mp4","3babf618841cea0800bd4c6bf94d86ce455cc7e53cd351f64e0a80d6598f3895",27881),
    "control":("control.mkv","2396db6d48ebaa888006f9cb4dd5e1bc5b93da082e47493bd1131fca71c76571",93),
}


def setup(root, case, mode):
    import cv2, numpy as np
    import worker
    if sha256(Path(worker.__file__).read_bytes()).hexdigest()!="31e84e8a6d9824e007a61dcf9cfcfcf1fd2d1feb651200a2577bcd917d5503be":
        raise ValueError("worker source")
    name,expected,n=PIN[case]
    path=root/name
    with path.open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=expected:
            raise ValueError("unapproved source SHA")
    binding=worker.bind()
    if cv2.__version__!="5.1.0" or np.__version__!="2.3.5":
        raise ValueError("unfrozen visual dependencies")
    from evidenweft_runtime import relations as r
    src,clock=r.probe_source(path)
    if src["sha256"]!=expected or any(a["pts"]>=b["pts"] for a,b in zip(clock,clock[1:])):
        raise ValueError("source clock mismatch")
    plan=defaultdict(list)
    for tag,pairs in r.comparison_plan(clock,"scale").items():
        for p in pairs:
            plan[p].append(tag)
    if len(plan)!=n:
        raise ValueError("unexpected ordered plan size")
    chosen=sorted(plan)
    if mode=="8":
        chosen=chosen[:8]
    elif mode=="288":
        chosen=chosen[:288]
    elif mode=="96":
        # Canonical contiguous strata, keep all witness/intermediate frames.
        k=len(chosen)
        starts=(0,k//2,max(0,k-32))
        chosen=sorted({p for s in starts for p in chosen[s:s+32]})
    end=max(j for _,j in chosen)+1
    size=320,max(8,round(src["height"]*320/src["width"]))
    t,c=time.perf_counter_ns(),time.process_time_ns()
    # No partial decode shortcuts: exact native source prefix required by all chosen roots.
    frames=[]
    for bgr in r.raster_stream(path,size,end,ordinals=None if end==len(clock) else list(range(end))):
        gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
        gray.flags.writeable=False
        frames.append(gray)
    if len(frames)!=end:
        raise ValueError("incomplete raster support")
    prep=dict(wall_ns=time.perf_counter_ns()-t,cpu_ns=time.process_time_ns()-c,
              frames=end,decoded_bytes=end*size[0]*size[1]*3,gray_bytes=sum(g.nbytes for g in frames),
              n_plan=n,roots=len(chosen),source=expected,cv_build=binding["cv_build"],
              numpy=np.__version__,opencv=cv2.__version__)
    return r, src, clock, {p:plan[p] for p in chosen}, frames, prep


def compile_loop(r,src,clock,pairs,frames, hooks, run_e, meter=None):
    from lifecycle import encode
    from local_observation import fit, correspond
    import paged
    if sha256(Path(r.__file__).read_bytes()).hexdigest()!=screen.REL:
        raise ValueError("frozen relationship source")
    raw=inspect.getsource(r.compute_relations)
    body=raw[raw.index("    params = Parameters()"):raw.index("    for win, dirty in dirty_by_win.items():")]
    body=paged.change(body,"    for (i, j), modes in sorted(by_pair.items()):",
       "    for ordinal,((i,j),modes) in enumerate(sorted(by_pair.items())):\n"
       "        new_root(i,j,(clock[i]['pts'],clock[j]['pts']),int(clock[i]['seconds']//30),modes,ordinal)")
    body=paged.change(body,"            items.append(item)","            seal(item,observations if witness_arms else {})")
    if meter is not None:
        for expr,tag in (
            ("a, b, error, methods, counts = source_tracks(", "'track'"),
            ('plain = describe_groups(', "'R1-group'"),
            ('arms["R1"] = relation_rows(', "'R1'"),
            ('coherent = describe_groups(', "'coherent-group'"),
            ('reference, hulls = reference_model(', "'R4-fit'"),
            ('arms[arm] = relation_rows(', "arm"),
            ('status, r0 = fit_point_support(', "'R0'"),
            ('witness_pair(item, grays, combined)', "'joint-witness'"),
        ):
            anchored=[line for line in body.splitlines() if line.lstrip().startswith(expr)]
            if len(anchored)!=1:
                raise ValueError("unfrozen audit scope: "+expr)
            line=anchored[0]
            indent=line[:len(line)-len(line.lstrip())]
            body=paged.change(body,line,indent+"at("+tag+")\n"+line+"\n"+indent+"at('root-mixed')")
    if run_e:
        if meter is not None:
            body+="    at('E-composition')\n"
        body+="    end_e({k:build_evolution(e_rows[k]) for k in ('R3','R4')})\n"
    point_ids=[r.frame_id(src["sha256"],x["frame"],x["pts"],src["time_base"]) for x in clock]
    digest=sha256()
    checkpoint=os.environ.get("NER02_PRIVATE_CHECKPOINT")
    progress=Path(checkpoint) if checkpoint and meter else None
    if progress and (not progress.is_absolute() or progress.exists()
                     or progress.is_relative_to(HERE.parents[2])):
        raise ValueError("use a fresh private checkpoint path outside the repository")
    seen=Counter()
    def seal(item, witnessed):
        # Full native root output and every witness in order, including nulls.
        digest.update(encode([item,witnessed]))
        seen["roots"]+=1
        if progress and seen["roots"]%128==0:
            draft=progress.with_suffix(".pending")
            rows=meter.sites.values()
            data=dict(status="incomplete", completed_roots=seen["roots"],selected_roots=len(pairs),
                      norm_calls=sum(r["count"] for r in rows if r["callee"]=="norm"),
                      logical_norms=sum(r["norms"] for r in rows),
                      lk_calls=sum(r["count"] for r in rows if r["callee"]=="lk"))
            draft.write_text(json.dumps(data,separators=(",",":"))+"\n")
            draft.replace(progress)

    def end_e(out):
        digest.update(encode(out))
        for arm,obj in out.items():
            seen[f"{arm}_E_chains"]=len(obj["chains"])
            seen[f"{arm}_E_extended"]=len(obj["extended"])
    g=dict(vars(r),points=point_ids,clock=clock,work_grays=frames,grays=frames,by_pair=pairs,
           guarded_box=None,active_cache_root=None,scoped=False,enabled_set=set(r.RELATION_OPTIONS),
           evolution_arms={"R3","R4"},evolution_pairs={p for p,tags in pairs.items()
              if set(tags)&{"long","near"}},seal=seal,fit=fit,correspond=correspond,
              new_root=meter.new_root if meter else lambda *a:None,at=meter.at if meter else None,end_e=end_e,
              **hooks)
    exec(compile("def run():\n"+body,"<ner02 pinned root loop>","exec"),g)
    return g["run"],seen,digest


def audit(r,src,clock,pairs,frames,kind):
    m=None if kind=="plain" else Meter(deep=kind=="audit-trace")
    run,count,seal=compile_loop(r,src,clock,pairs,frames,{},True,m)
    t,c=time.perf_counter_ns(),time.process_time_ns()
    before=fs_snapshot()
    with install(m) if m else nullcontext():
        run()
    wall=time.perf_counter_ns()-t
    cpu=time.process_time_ns()-c
    assert count["roots"]==len(pairs)
    return dict(wall_ns=wall,cpu_ns=cpu,counts=count,seal=seal.hexdigest(),
                meter=m.report() if m else None,resources_before=before,resources_after=fs_snapshot())


def candidate_matrix(r,src,clock,pairs,frames):
    # Freeze identical per-root raw geometry inputs outside the paired candidate timing.
    # Use stock capture only; contains rows for this task in memory, never on disk.
    from lifecycle import encode
    from attribute import install
    captured=[]
    def capture(groups,a,b,reference,hulls,fit_fn):
        captured.append((groups,a,b,reference,hulls,fit_fn))
        return r.relation_rows(groups,a,b,reference,hulls,fit_fn)
    run,count,_=compile_loop(r,src,clock,pairs,frames,{"relation_rows":capture},False)
    run()
    if count["roots"]!=len(pairs):
        raise ValueError("incomplete prefix")
    prep,tail=screen.approaches()
    def bank(items):
        # Same groups list is passed to R3 and R4 of one root; bound by lifetime.
        # Verify consumers adjacent and forbid identity reuse from any older entry.
        prev=obj=None
        for args in items:
            groups=args[0]
            if groups is not prev:
                obj=fn(groups)
                prev=groups
            yield obj,args
    arms=[]
    for where in ("stock","bounded","bounded","stock"):
        s=Counter()
        fn=prep if where=="stock" else screen.improve(prep,s)
        d=sha256()
        m=Meter()
        # Counters are diagnostics for exactly these replayed prefixes and tails.
        # Stopwatch separate: wrapper overhead must not be counted as optimization.
        before=fs_snapshot()
        t=time.perf_counter_ns()
        cpu=time.process_time_ns()
        for f,args in bank(captured):
            d.update(encode([[(float(score).hex(),u["id"],v["id"]) for score,u,v,*_ in f],
                             tail(f,*args[1:])]))
        elapsed=dict(wall_ns=time.perf_counter_ns()-t,cpu_ns=time.process_time_ns()-cpu)
        after=fs_snapshot()
        check=sha256()
        cstats=Counter()
        fn=prep if where=="stock" else screen.improve(prep,cstats)
        with install(m):
            for f,args in bank(captured):
                check.update(encode([[(float(score).hex(),u["id"],v["id"]) for score,u,v,*_ in f],
                                 tail(f,*args[1:])]))
        assert check.hexdigest()==d.hexdigest()
        stats=m.report()
        arms.append(dict(arm=where,phases=elapsed,seal=d.hexdigest(),resources_before=before,
              resources_after=after,bounded=cstats,api_calls=stats["norm_calls"],
              mathematical_norms=stats["logical_norms"],lk_calls=stats["lk_calls"]))
    if len({a["seal"] for a in arms})!=1:
        raise ValueError("native ordered candidate or measurements changed")
    return dict(rows=arms,same_input_root_counts=count,consumer_calls=len(captured),
                scope="isolated existing URO-08 shared R3/R4 prefix + ordered native measurement tails on stock inputs")


def witness_matrix(r,src,clock,pairs,frames):
    from lifecycle import encode
    captured=[]
    def capture(item,grays,obs):
        captured.append(({"frame_indices":item["frame_indices"]},deepcopy(obs)))
        return r.witness_pair(item,grays,obs)
    run,n,_=compile_loop(r,src,clock,pairs,frames,{"witness_pair":capture},False)
    run()
    if n["roots"]!=len(pairs):
        raise ValueError("incomplete stock source capture")
    arms=[]
    for cap in (-1,64,1024,1024,64,-1):
        counters=Counter()
        fn=r.witness_pair if cap<0 else witness.prepare(r.witness_pair,counters,cap)
        prepared=[(item,deepcopy(obs)) for item,obs in captured]
        digest=sha256()
        before=fs_snapshot()
        t=time.perf_counter_ns()
        cpu=time.process_time_ns()
        for item,obs in prepared:
            fn(item,frames,obs)
            digest.update(encode(obs))
        wall=time.perf_counter_ns()-t
        run_cpu=time.process_time_ns()-cpu
        after=fs_snapshot()
        # Separate calls assay, compare actual inputs and each ordered output again.
        assay=Meter()
        check=sha256()
        diag=Counter()
        check_fn=r.witness_pair if cap<0 else witness.prepare(r.witness_pair,diag,cap)
        with install(assay):
            for item,obs in captured:
                trial=deepcopy(obs)
                check_fn(item,frames,trial)
                check.update(encode(trial))
        assert check.hexdigest()==digest.hexdigest()
        assert cap<0 or counters==diag
        report=assay.report()
        arms.append(dict(cap=cap,bounded_stats=counters,wall_ns=wall,cpu_ns=run_cpu,
                         seal=digest.hexdigest(),norm_calls=report["norm_calls"],lk_calls=report["lk_calls"],
                         mathematical_norms=report["logical_norms"],before=before,after=after))
    assert len({a["seal"] for a in arms})==1
    assert len({a["lk_calls"] for a in arms})==1
    return dict(rows=arms,self_contained_witness_groups=len(captured),
                scope="Isolated native full witness_pair: includes unchanged forward/backward LK, complete ordered outputs, unchanged E dependencies, not E runner.")


def joint_root_matrix(r,src,clock,pairs,frames):
    # Candidate masks and witness decisions tested together through complete
    # relation root execution and induced E. Not full request, space or proof.
    ordinary,tail=screen.approaches()
    rows=[]
    for mode in ("prior","both","both","prior"):
        sc=Counter()
        wc=Counter()
        prep=ordinary if mode=="prior" else screen.improve(ordinary,sc)
        wit=r.witness_pair if mode=="prior" else witness.prepare(r.witness_pair,wc,64)
        last,ranked=None,None
        def ranked_tail(groups,*args):
            nonlocal last,ranked
            if groups is not last:
                ranked=prep(groups)
                last=groups
            return tail(ranked,*args)
        hooks={"relation_rows":ranked_tail,"witness_pair":wit}
        run,n,d=compile_loop(r,src,clock,pairs,frames,hooks,True)
        before=fs_snapshot()
        t=time.perf_counter_ns()
        c=time.process_time_ns()
        run()
        elapsed=dict(wall_ns=time.perf_counter_ns()-t,cpu_ns=time.process_time_ns()-c)
        after=fs_snapshot()
        rows.append(dict(arm=mode,seal=d.hexdigest(),phases=elapsed,counts=n,screen=sc,
                         witness=wc,before=before,after=after))
    assert len({r["seal"] for r in rows})==1 and all(r["counts"]["roots"]==len(pairs) for r in rows)
    return dict(rows=rows,scope="complete ordered root graph on identical predecoded frames plus induced E; excludes full spatial, request time and proof.")


def sift_matrix(r,src,clock,pairs,frames):
    rows=[]
    for mode in ("stock","gated","gated","stock"):
        stats=Counter()
        tracker=sift.replace(r.source_tracks,stats,mode=="gated")
        run,n,d=compile_loop(r,src,clock,pairs,frames,{"source_tracks":tracker},True)
        before=fs_snapshot()
        t,c=time.perf_counter_ns(),time.process_time_ns()
        run()
        timed=dict(wall_ns=time.perf_counter_ns()-t,cpu_ns=time.process_time_ns()-c)
        after=fs_snapshot()
        rows.append(dict(arm=mode,seal=d.hexdigest(),phases=timed,counts=n,sift=stats,
                         before=before,after=after))
    assert len({r["seal"] for r in rows})==1 and all(r["counts"]["roots"]==len(pairs) for r in rows)
    return dict(rows=rows,scope="exploratory same candidate tracks / complete ordered root outputs and induced E; same compute support")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("--case",choices=PIN,default="298")
    cli.add_argument("--roots",choices=("all","8","96","288"),default="96")
    cli.add_argument("--action",choices=("plain","audit","audit-trace","pair","witness","integration","sift"),default="audit")
    a=cli.parse_args()
    if not __debug__ or a.action in ("pair","witness","integration","sift") and a.roots=="all":
        raise ValueError("this replay holds only bounded candidate inputs")
    r,src,clock,pairs,frames,info=setup(a.root,a.case,a.roots)
    if a.action=="pair":
        data=candidate_matrix(r,src,clock,pairs,frames)
    elif a.action=="witness":
        data=witness_matrix(r,src,clock,pairs,frames)
    elif a.action=="integration":
        data=joint_root_matrix(r,src,clock,pairs,frames)
    elif a.action=="sift":
        data=sift_matrix(r,src,clock,pairs,frames)
    else:
        data=audit(r,src,clock,pairs,frames,a.action)
    print(json.dumps(dict(info=info,result=data,affinity=sorted(os.sched_getaffinity(0))),allow_nan=False,indent=2))
