"""Targeted negative control: change one text while retaining identical visual support.

Stores only the measurement and address diff, never a semantic claim.
"""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from inputs_q5 import prepare, ensure
from protocol import CASES


def diff(a,b,path=""):
    if isinstance(a,dict) and isinstance(b,dict) and a.keys()==b.keys():
        return sum([diff(a[k],b[k],path+"/"+k) for k in a],[])
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        return sum([diff(x,y,path+"/"+str(i)) for i,(x,y) in enumerate(zip(a,b))],[])
    return [] if a==b and type(a)==type(b) else [{"path":path,"off":a,"on":b}]


def collect(media, info, weights, flag):
    from adapters import RuntimeAdapters
    from host import Runtime, Limits, trace

    grant = dict(task_id="fixed-trajectory:semantic", source=info["source"],
                 scope="pinned-clip:grant-1:stream-0:tb-1-1000")
    task = dict(**grant, question="What information is available on this generated source?")
    actions = CASES["semantic"]["actions"] + [dict(stop="UNKNOWN", reason="no semantic judgment in fixed traces")]
    with RuntimeAdapters(media,grant,weights=weights,reuse=flag) as a:
        runtime = Runtime(task,a.algorithms(),authorize=lambda req: all(req.get(k)==v for k,v in grant.items()),
                          costs=a.costs(),limits=Limits(calls=2,candidates=16,observations=1,
                                  samples=1024,features=1024,context_bytes=1<<20,context_images=1))
        report=runtime.run(trace(actions),mode="fixed_trajectory")
        rows=report["view"]["history"]
        ensure(len(rows)==2 and all(not r["error"] for r in rows), "failed to score")
        stats={k:v for k,v in a.stats().items() if k in ("image_encodings","text_encodings","feature_hits","model_loads","text_hits")}
        return [{k:v for k,v in r["result"].items() if k!="metrics"} for r in rows],stats


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory() as d:
        path,info=prepare("short",Path(d))
        left,a=collect(path,info,Path(sys.argv[1]),False)
        right,b=collect(path,info,Path(sys.argv[1]),True)
        delta=diff(left,right)
        addr=lambda batch:[[(r["ordinal"],r["pts"],r["nominations"]) for r in x["candidates"]] for x in batch]
        print(json.dumps(dict(source=info["source"],status="IDENTICAL" if not delta else "REJECT_EXACT",
                              same_addresses_and_ranks=addr(left)==addr(right),
                              off=a,on=b,changes=delta),indent=2))
