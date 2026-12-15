"""One real Q6 host request, timed by parent. No archived runtime data input."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from checkpoint import Checkpoint,Limits
from cases import CASES,PROTOCOL

def ensure(x,m):
    if not x:
        raise ValueError(m)

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

SUB=["moon","pause","moon","not seen","moon","pause","moon","moon"]

def spec(name, index):
    if name in {"qcsf","events","aks"}:
        q=dict(grid=16,texts=["a colored shape","a rectangle on a screen"])
    elif name in {"delta","ew"}:
        q=dict(grid=16)
    elif name=="fine":
        q=dict(bounds_pts=[0,1000],roi=[0,0,90,60])
    elif name=="subtitle":
        q=dict(start=0,end=3,query=SUB[index%len(SUB)],cursor=0,page_size=2,channel="subtitle")
    else:
        q={}
    return dict(algorithm=name,query=json.dumps(q),limit=8 if name in {"qcsf","events","aks"} else 4,
                gap="Verify the registered computation boundary",expect="Live outputs and optional original receipt")

def child(packet):
    ensure(packet["protocol"]==PROTOCOL,"unexpected protocol")
    name=packet["case"]
    cfg=CASES[name]
    video=Path(packet["video"]).resolve()
    ensure(sha(video)==packet["source"],"source changed")
    grant=dict(task_id="qcsf6-acceptance-"+name,source=packet["source"],scope="fixture-whole-stream0-v1")
    order=cfg["order"]
    waves=[]
    if cfg["parallel"]:
        waves.append([spec(order[0],0),spec(order[1],1)])
        waves.extend([[spec(n,i)] for i,n in enumerate(order[2:],start=2)])
    else:
        waves=[[spec(n,i)] for i,n in enumerate(order)]
    wants_picture="overview" in order
    next_wave=iter(waves)
    inspected=False
    disclosed=False
    witness=None
    def provider(v):
        nonlocal inspected,disclosed,witness
        if wants_picture and not inspected and v["history"]:
            first=next((h for h in v["history"] if h["algorithm"]=="overview"),None)
            if first and first["eligible"]:
                witness=dict(call_id=first["call_id"],id=first["eligible"][0])
                inspected=True
                return dict(inspect=[witness],gap="Check an original independently",expect="Original source receipt")
        w=next(next_wave,None)
        if w is not None:
            return dict(calls=w,parallel=len(w)>1)
        if witness and not disclosed:
            disclosed=True
            return dict(disclose=dict(images=[witness]))
        return dict(stop="UNKNOWN",reason="These observations do not establish a semantic claim")
    with Checkpoint(video,grant,allowed_root=video.parent,enable=tuple(dict.fromkeys(order)),
            ew_root=packet["ew"],pl_root=packet["pl"],weights=packet["weights"],aks_root=packet["aks"],
            grid=16,capacity=cfg["capacity"],reuse=cfg["reuse"],observer=wants_picture,
            parallel_safe=("delta","ew") if cfg["parallel"] else ()) as c:
        r=c.run("QCSF-6 consolidation regression",provider,
                limits=Limits(calls=32,candidates=256,samples=None,features=None,observations=2,
                              context_bytes=2<<20,context_images=1,parallel=2))
    internal=c.stats()
    ensure(r["status"]=="UNKNOWN" and r.get("view") and r["metrics"]["calls"]==len(order)
           and "semantic claim" in r["reason"],r.get("reason"))
    observed=[]
    ops=[]
    for h in r["view"]["history"]:
        k=h["request"]["algorithm"]
        result=h["result"]
        ensure(h["error"] is None,(name,k,h["error"]))
        ensure(result["status"] != "NOT_APPLICABLE",(name,k,result))
        ops.append(dict(algorithm=k,eligible=h["eligible"],status=h["status"],
                        result_keys=sorted(result.keys()),elapsed_ns=h["elapsed_ns"]))
        for rec in h["receipts"]:
            ensure(rec["semantic_support"]=="requires_independent_review","observation over-claim")
            observed.append({key:rec[key] for key in ("ordinal","pts","sha256_rgb","time_base","semantic_support")})
    if wants_picture:
        ensure(len(observed)==1 and observed[0]["ordinal"]==0 and
               observed[0]["sha256_rgb"]==packet["first_sha256_rgb"],"independent proof mismatch")
        ensure(r["budgets"]["context"]["images"]==1,"earlier proof disappeared from context")
    return dict(protocol=PROTOCOL,case=name,status=r["status"],source=packet["source"],
                budgets=r["budgets"],metrics=r["metrics"],observed=observed,operations=ops,
                telemetry=internal,scope="fixed research trajectory, no provider inference")


if __name__=="__main__":
    print(json.dumps(child(json.load(sys.stdin)),sort_keys=True))
