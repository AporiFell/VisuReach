"""Opt-in relation micro-dependency trial on genuine Q6 full+relations calls.

Compile just the pinned upstream relation_rows, with two exact local changes.
This is not a Rust implementation, product fork, or a benchmark bypass.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import inspect
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
VSE=HERE.parents[1]
sys.path[:0]=[str(VSE/"aks-l-qcsf6"),str(VSE/"aks-l-qcsf5"/"bench")]
from test_checkpoint import ask, moving, STOP, LOOK, REF
from checkpoint import Checkpoint, Limits, trace, source_digest, require
from inputs_q5 import prepare
from adapters import EW, checkout


def replacement(fn):
    old=inspect.getsource(fn)
    a='    moving = [g["before"] for g in groups if np.linalg.norm(g["delta"]) >= 2.25]'
    b='        raw_motion = max(np.linalg.norm(u["delta"]), np.linalg.norm(v["delta"]))'
    require(old.count(a)==old.count(b)==1,"pinned source layout changed")
    code=old.replace(a,'    norm_by_identity = {id(g): np.linalg.norm(g["delta"]) for g in groups}\n'
                       '    moving = [g["before"] for g in groups if norm_by_identity[id(g)] >= 2.25]')
    code=code.replace(b,'        raw_motion = max(norm_by_identity[id(u)], norm_by_identity[id(v)])')
    local={}
    exec(compile(code,fn.__code__.co_filename,"exec"),fn.__globals__,local)
    return local[fn.__name__]


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def run(p, ew, mode):
    from evidenweft_runtime import relations
    orig=relations.relation_rows
    method=replacement(orig) if mode=="reuse" else orig
    counters=dict(relation_rows_calls=0,groups=0,local_cpu_ns=0)
    def wrap(groups,*args):
        # Count calls/groups without replaying the algorithm's rejected pairs.
        counters["relation_rows_calls"]+=1
        counters["groups"]+=len(groups)
        t=process_time_ns()
        try:
            return method(groups,*args)
        finally:
            counters["local_cpu_ns"]+=process_time_ns()-t
    g=dict(task_id="uro2-plan",source=source_digest(p),scope="whole:stream0:v1")
    with patch.object(relations,"relation_rows",wrap):
        t=perf_counter_ns()
        with Checkpoint(p,g,allowed_root=p.parent,enable=("full","relations"),ew_root=ew) as cp:
            answer=cp.run("Check an original, not inferred continuity.",
                          trace([ask("full",4),LOOK,ask("relations",4),
                                 dict(disclose=dict(images=[REF])),STOP]),
                          mode="regression",limits=Limits(context_images=1))
            history=answer["view"]["history"]
            require(len(history)==2 and all(h["error"] is None for h in history),"incomplete request")
            result=deepcopy(history[-1]["result"])
            receipt=result["receipt"]
            proof,=history[0]["receipts"]
            routes=json.loads(cp.artifact("c2","routes.json"))
            # Public reply timing metadata is not used for exact relation parity.
            exact=dict(routes_sha256=digest(routes), records_sha256=digest(result["records"]),
                       full_ordinals=history[0]["eligible"],
                       proof={k:proof[k] for k in ("ordinal","pts","sha256_rgb","time_base","semantic_support")})
            counters.update(evolution_records=receipt["evolution_records"],
                            relation_frames=receipt["raster_count"])
        counters["wall_ns"]=perf_counter_ns()-t
    return dict(mode=mode, exact=exact, counters=counters)


def main():
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument("--ew",type=Path,required=True)
    q.add_argument("--output",type=Path,required=True)
    a=q.parse_args()
    checkout(a.ew,EW,["p1","evidenweft_runtime"])
    rows=[]
    with tempfile.TemporaryDirectory(prefix="uro2-rel-norm-") as t:
        root=Path(t)
        for i,case in enumerate(("positive","empty")):
            p=moving(root/"moving.mkv") if i==0 else prepare("short",root)[0]
            arms=[]
            for mode in (("stock","reuse") if i==0 else ("reuse","stock")):
                arms.append(dict(case=case,**run(p,a.ew,mode)))
                print(case,mode,arms[-1]["counters"],file=sys.stderr,flush=True)
            require(arms[0]["exact"]==arms[1]["exact"],"changed relation routes or original")
            require(arms[0]["counters"]["evolution_records"]==(28 if i==0 else 0),"unexpected evolution fixture")
            rows.extend(arms)
    with a.output.open("x") as w:
        json.dump(dict(rows=rows,scope="within-worker diagnostic; order partly counterbalanced; not isolated timing"),w,indent=2,sort_keys=True)
        w.write("\n")


if __name__=="__main__":
    main()
