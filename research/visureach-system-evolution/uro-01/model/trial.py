"""Launch balanced, isolated process pairs with two complete, independent Q6 requests each."""
from pathlib import Path
import gc, json, sys, tempfile
from time import perf_counter_ns as ns
from hashlib import sha256
import psutil
from resource import getrusage,RUSAGE_SELF,RUSAGE_CHILDREN

from lifecycle import BASE, ScopedCheckpoint, Pool, Checkpoint, require
from checkpoint import Limits
sys.path.insert(0, str(BASE/"aks-l-qcsf5"/"bench"))
from process_meter import launch, wire
from inputs_q5 import prepare
sys.path.insert(0, str(BASE/"aks-l-qcsf6"/"bench"))
from worker import spec

ARMS = ["stock", "fresh", "resident", "overlap"]


def cpu():
    r = [getrusage(k) for k in (RUSAGE_SELF, RUSAGE_CHILDREN)]
    return round(sum(x.ru_utime+x.ru_stime for x in r)*1e9)


def request(arm, pool, index, metadata, file):
    grant=dict(task_id=f"uro-{index}",source=metadata["source"],scope="whole-stream0")
    names=("qcsf","events","overview")
    order=iter(names)
    ref=None
    def provider(view):
        nonlocal ref
        name=next(order,None)
        if name:
            return dict(calls=[spec(name,0)],parallel=False)
        if not ref:
            h=view["history"][-1]
            ref=dict(call_id=h["call_id"],id=h["eligible"][0])
            return dict(inspect=[ref],gap="Check exact source",expect="Original")
        if not view["images"]:
            return dict(disclose=dict(images=[ref]))
        return dict(stop="UNKNOWN",reason="Proposals and one original do not answer the question")

    cls, kw=(Checkpoint,{}) if arm=="stock" else (ScopedCheckpoint,dict(pool=pool))
    start, c0=ns(),cpu()
    with cls(file,grant,allowed_root=file.parent,enable=names,weights=pool.weights,**kw) as c:
        result=c.run("Inspect two semantic dimensions and a source anchor",provider,
                     limits=Limits(calls=4,candidates=32,samples=40,features=64,observations=1,
                                   context_images=1,context_bytes=2<<20))
    end,c1=ns(),cpu()
    require(result["status"]=="UNKNOWN" and result["budgets"]["context"]["images"]==1, result.get("reason"))
    metrics=c.stats()
    m=metrics["adapters"]
    require(m["image_encodings"]==16 and m["feature_hits"]==16 and m["text_encodings"]==2
            and m["decoded_frames"]==16 and m["probes"]==1 and not c.adapters.model and
            not (m["text_bytes"] or m["feature_bytes"] or m["rgb_bytes"]),m)
    ops=[]
    for h in result["view"]["history"]:
        require(h["error"] is None,h["error"])
        op={k:v for k,v in h["result"].items() if k!="metrics"}
        ops.append(dict(payload=op,status=h["status"],eligible=h["eligible"]))
    require(len(ops)==3 and all(x["eligible"] for x in ops), "nonempty outputs required")
    rec,=result["view"]["history"][-1]["receipts"]
    require(rec["semantic_support"]=="requires_independent_review" and rec["ordinal"]==rec["pts"]==0
            and rec["sha256_rgb"]==metadata["first_sha256_rgb"] and rec["time_base"]=="1/1000"
            and rec["source"]==grant["source"] and rec["task_id"]==grant["task_id"],"proof mismatch")
    receipt={k:rec[k] for k in ("source","task_id","stream","pts","ordinal","time_base",
                               "semantic_support","sha256_rgb")}
    gc.collect()
    return dict(task=index,wall_ns=end-start,cpu_ns=c1-c0,
                idle_rss=psutil.Process().memory_info().rss,
                lifecycle=dict(getattr(c,"timers",{})), adapter=m,mcp=metrics["mcp"],
                proof=receipt, output_sha256=sha256(wire(ops)).hexdigest(),
                loads=m["model_loads"] if arm=="stock" else c.timers["loads"])


def worker(job):
    arm=job["arm"]
    p=Pool(job["weights"], resident=arm in ("resident","overlap"), overlap=arm=="overlap")
    rows=[request(arm,p,i,item["meta"],Path(item["path"])) for i,item in enumerate(job["inputs"])]
    p.close()
    return dict(arm=arm,tasks=rows)


def compare(rows):
    expected=[(t["proof"],t["output_sha256"]) for t in rows[0]["tasks"]]
    for row in rows:
        arm=row["arm"]
        require([(t["proof"],t["output_sha256"]) for t in row["tasks"]]==expected,"equivalence failed")
        require([t["loads"] for t in row["tasks"]]==[1,int(arm in ("stock","fresh"))],"load count")
        if arm!="stock":
            require(all(t["lifecycle"]["verify_assets_ns"]>0 for t in row["tasks"]),"asset verification")
    return True


if __name__=="__main__":
    if len(sys.argv)==1:
        print(json.dumps(worker(json.load(sys.stdin))))
    else:
        _,weights,out,*arms=sys.argv
        rows=[]
        with tempfile.TemporaryDirectory() as tmp:
            inputs=[dict(path=str(p),meta=m) for p,m in (prepare(k,Path(tmp)) for k in ("short","intra"))]
            for r,order in enumerate([arms] if arms else [ARMS,ARMS[::-1]]):
                for name in order:
                    require(name in ARMS,"arm")
                    packet=dict(arm=name,weights=str(Path(weights).resolve()),inputs=inputs)
                    row=launch(Path(__file__),packet)
                    rows.append(dict(row,repeat=r))
                    print(r,name,row["cost"]["wall_ns"]/1e9,flush=True)
                    compare(rows)
                    Path(out).write_text(json.dumps(dict(sources=[x["meta"] for x in inputs],rows=rows),
                                                   sort_keys=True,indent=2)+"\n")
