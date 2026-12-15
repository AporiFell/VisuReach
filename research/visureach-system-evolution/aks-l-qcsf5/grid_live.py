"""Execute exact grid choices with live CLIP, including a true AMR proposal path."""
from argparse import ArgumentParser
import json
from pathlib import Path
import resource
import time

from adapters import RuntimeAdapters
from grid_bench import LEVELS,Q3,clock,decode,positive_focus,require,score,sha
from host import Runtime,Limits
from sampling import plan,extend,gaps

METHODS=("equal","nested","incremental","amr")


def run(video, method, weights, ew):
    before=time.perf_counter()
    frozen=json.loads(Q3.read_bytes())
    meta=frozen["request"]
    require(sha(video)==meta["sha256"],"wrong pinned synthetic input")
    ix,tb,points=clock(video)
    require((ix,list(tb))==(meta["stream"],meta["time_base"]),"source stream or clock mismatch")
    span=tuple(meta["span"])
    steps=plan("incremental" if method=="amr" else method,points,span,LEVELS)
    coarse,probe=(decode(video,steps[0]) if method=="amr" else ({},None))
    focus=positive_focus(coarse,steps[0],span) if coarse else ()
    task=dict(task_id="grid-"+method,source=meta["sha256"],scope="pinned-synthetic-stream0-whole-file")
    info=dict(task,question="Compare fixed supports on the same two CLIP queries")
    guard=lambda v: all(v.get(k)==x for k,x in task.items()) and sha(video)==task["source"]
    trace=[]
    status=[]
    amr_advances=[]
    i=0
    pending=None
    seeds=steps[0]
    def call(n,q,maxk,reason):
        return dict(calls=[dict(algorithm=n,query=json.dumps(q),limit=maxk,
                                gap=reason,expect="Proposal only, not an observation")])
    def provider(view):
        nonlocal i,pending,seeds
        if i>=len(LEVELS):
            return dict(stop="UNKNOWN",reason="Candidate comparison only, with no evidence inspection")
        if i and method=="amr" and focus and pending is None:
            j=int(i-1)%len(focus)
            lo,hi=focus[j]
            selected=[ordinal for ordinal,p in points if lo<=p<hi]
            if selected:
                pending=selected
                return call("amr",dict(points=selected,bounds_pts=[points[selected[0]][1],
                            points[selected[-1]][1]]),min(8,len(selected)),
                            "Look in the range nominated by a coarse RGB-change crossing")
        if pending is not None:
            last=view["history"][-1]
            require(last["algorithm"]=="amr" and last["error"] is None,
                    "AMR refinement did not run")
            seen=set(seeds)
            adds=[points[int(s)] for s in last["eligible"] if points[int(s)] not in seen]
            keep=adds[:max(0,LEVELS[i]-len(seeds))]
            amr_advances.append([x[0] for x in keep])
            seeds=extend(points,span,tuple(sorted((*seeds,*keep))),LEVELS[i])
            pending=None
            q=seeds
        else:
            q=steps[i]
        i+=1
        trace.append(q)
        return call("qcsf",dict(points=[v[0] for v in q],texts=["a photograph of a cat","a cup of coffee"]),
                    8,"Compare semantics on the requested original support")
    with RuntimeAdapters(video,task,ew_root=ew,weights=weights,grid=16,
                         capacity=32<<20,feature_bytes=4<<20,reuse=True) as adapter:
        chooser=Runtime(info,adapter.algorithms(),authorize=guard,costs=adapter.costs(),
                        limits=Limits(calls=6,candidates=64,samples=512,features=130,
                                      observations=0,context_bytes=262144))
        r=chooser.run(provider,mode="fixed-grid-control")
        counts=adapter.stats()
        require(r["reason"]=="Candidate comparison only, with no evidence inspection"
                and len(trace)==3,"incomplete real CLIP requests")
        qcsf=[row for row in r["view"]["history"] if row["request"]["algorithm"]=="qcsf"]
        require(len(qcsf)==3 and all(row["error"] is None and row["eligible"]
                and row["result"]["support"]==[v[0] for v in proposed]
                for row,proposed in zip(qcsf,trace,strict=True)),"wrong or incomplete live supports")
        status=[dict(wall_ns=row["elapsed_ns"],metrics=row["result"]["metrics"],
                     digest=row["result"]["field_sha256"]) for row in qcsf]
    this,children=[resource.getrusage(k) for k in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)]
    return dict(method=method,source=task["source"],counts=counts,focus_probe=probe,amr_adds=amr_advances,
                budgets=r["budgets"],wall_s=time.perf_counter()-before,
                worker_cpu_s=this.ru_utime+this.ru_stime,child_cpu_s=children.ru_utime+children.ru_stime,
                worker_peak_kib=this.ru_maxrss,largest_child_kib=children.ru_maxrss,
                rounds=[dict(addresses=x, gap_seconds=float(max(gaps(x,span,tb))),
                             **score(x,frozen["labels"],dict(points),tb),**stats)
                        for x,stats in zip(trace,status,strict=True)],
                limitation="one fresh process per arm; synthetic photo timeline, no actual observation or semantic evaluation")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("method",choices=METHODS)
    p.add_argument("video",type=Path)
    p.add_argument("weights",type=Path)
    p.add_argument("--ew",type=Path)
    a=p.parse_args()
    if a.method=="amr" and a.ew is None:
        p.error("amr requires the pinned EvidenWeft checkout")
    print(json.dumps(run(a.video.resolve(),a.method,a.weights.resolve(),a.ew),indent=2))
