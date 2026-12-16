"""One real Q6 task. Full queue retained, no original or evidence requested."""
import json
from pathlib import Path
import sys
from lifecycle import Guarded, Pool, BASE, ns, require
from processes import launch, cpu, prepare, wire
from hashlib import sha256
import psutil, tempfile, os
from checkpoint import Limits, trace


def trajectory(case):
    cat = ["a cat", "a cup of coffee"]
    red = ["a red geometric object", "a blue moving shape"]
    swap = [red[0], "a green rectangle moving across the bottom of the image"]
    if case == "photo":
        return [("qcsf", n, cat) for n in (16, 17, 16)] + [
            ("qcsf", list(range(9)), cat),
            ("qcsf", [*range(8), 9, 10], cat),
            ("qcsf", [*range(8), 9, 10], cat[::-1]),
            ("events", [*range(8), 9, 10], cat[::-1])]
    if case == "evict":
        return [("qcsf", list(range(start, 16)), red) for start in (8, 0, 0, 8)]
    if case == "text":
        return [("qcsf", [0, 30, 59], q) for q in
                (red, swap, swap[::-1], red[:1], [" a red geometric object "],
                 red + red[:1], red)]
    if case != "short":
        raise ValueError(case)
    return [("qcsf", list(range(9)), q) for q in
            (red, swap, swap[::-1], red[:1], red + red[:1], red)] + [
        ("qcsf", list(range(1, 10)), red),
        ("events", list(range(1, 10)), red)]


def run(packet,pool):
    case, arm = packet["case"], packet["arm"]
    path = Path(packet["media"])
    grant = dict(task_id="numeric-" + case, scope="whole:stream0:v1", source=packet["source"])
    options = dict(allowed_root=path.parent, enable=["qcsf", "events"],
                   observer=False, weights=Path(packet["weights"]),
                   vector_cap={"short": 8*2048, "evict": 11*2048+512}.get(case, 16<<20))
    start,initial=ns(),cpu()
    cp=Guarded(path,grant,pool=pool,policy=arm,**options)
    actions = []
    for algorithm, support, texts in trajectory(case):
        grid = isinstance(support, int)
        n = support if grid else len(support)
        query = json.dumps({"texts": texts, "grid" if grid else "points": support})
        actions.append(dict(calls=[dict(algorithm=algorithm, query=query, limit=n*len(texts),
            gap="Unresolved location", expect="Independent proposals only")]))
    stop = dict(stop="UNKNOWN", reason="Proposals are not independent observations")
    with cp:
        r = cp.run("Locate", trace(actions + [stop]), mode="regression",
                   limits=Limits(candidates=512, context_bytes=4<<20, observations=0))
        hist = r["view"]["history"]
        assert r["reason"] == stop["reason"] and len(hist) == len(actions), r["decisions"]
        assert all(h["error"] is None and not h["receipts"] for h in hist), r["decisions"]
        results = [h["result"] for h in hist]
        assert all(out["status"] == "UNKNOWN" and out["proposal_only"] for out in results)
    return dict(case=case,outputs=results,stats=cp.stats()["adapters"],lifecycle=dict(cp.timers),
                retained_after=cp.store.payload,store=dict(cp.store.stats),batches=cp.batches,
                cap=cp.cap,source=packet["source"],wall_ns=ns()-start,cpu_ns=cpu()-initial,
                recipe=cp.bound)


def series(job):
    pool=Pool(job["weights"],resident=True)
    try:
        tasks=[run(packet,pool) for packet in job["packets"]]
        return dict(tasks=tasks,arm=job["arm"])
    finally:
        pool.close()


def digest(obj):
    return sha256(wire(obj)).hexdigest()


def strip(out):
    return {k: v for k, v in out.items() if k != "metrics"}


def scores(out):
    return {(row["ordinal"], row["pts"], key): value["cosine"]
            for row in out["candidates"] for key, value in row["matches"].items()}


def queues(out):
    return [[i for _, i in sorted((n["rank"], c["ordinal"]) for c in out["candidates"]
             for n in c["nominations"] if n["dimension"] == q)] for q in out["fields"]]


def compare(x, ref):
    a, b = scores(x), scores(ref)
    assert a.keys() == b.keys() and x["support"] == ref["support"]
    assert x["binding"] == ref["binding"] and x["status"] == ref["status"] == "UNKNOWN"
    assert x["proposal_only"] and ref["proposal_only"]
    if x["binding"]["algorithm"] == "qcsf":
        assert len(a) == len(x["fields"]) * len(x["support"])
    row = dict(output=digest(strip(x)), field=x["field_sha256"],
               exact=wire(strip(x)) == wire(strip(ref)),
               scores=len(a), changed=sum(a[k] != b[k] for k in a),
               max_delta=max((abs(a[k] - b[k]) for k in a), default=0),
               queue_changed=queues(x) != queues(ref),
               vision=x["metrics"].get("image_encodings", 0),
               text=x["metrics"].get("text_encodings", 0))
    if len(x["support"]) == 17:
        row["coffee"] = [[c["ordinal"], c["matches"]["q1"]["cosine"], c["matches"]["q1"]["rank"]]
                         for c in x["candidates"] if c["ordinal"] in (91, 196)]
    return row



def bench(photo,output):
    arms=["strict","historical_unsafe","fast_exact"]
    weights=os.environ["Q5_WEIGHTS"]
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        short,_=prepare("short",Path(tmp))
        refs={}
        for repeat,order in enumerate([arms,arms[::-1]]):
            for arm in order:
                packets=[]
                for case in ("photo","short","text","evict"):
                    path=photo if case=="photo" else short
                    src=sha256(path.read_bytes()).hexdigest()
                    assert src==("923c74202209ac9d0db93bc554c670f3c0d898d1eb1694ba1754b2d8b9172045"
                                if path==photo else "321e4e51f5ee57a18aaa60066e0b524d835e4edf4eae4286834470c2bf407d3a")
                    packets.append(dict(case=case,arm=arm,source=src,media=str(path),weights=weights))
                row=launch(Path(__file__),dict(arm=arm,packets=packets,weights=weights))
                row["repeat"]=repeat
                for task in row["tasks"]:
                    outputs=task.pop("outputs")
                    ref=refs.setdefault(task["case"],outputs)
                    checks=[compare(x,r) for x,r in zip(outputs,ref,strict=True)]
                    task.update(rounds=checks)
                    assert arm=="historical_unsafe" or all(c["exact"] and not c["queue_changed"] for c in checks)
                rows.append(row)
                print(arm,repeat,row["cost"]["wall_ns"],flush=True)
                Path(output).write_text(json.dumps(rows,indent=1)+chr(10))


if __name__=="__main__":
    if len(sys.argv)==1:
        print(json.dumps(series(json.load(sys.stdin))))
    else:
        bench(Path(sys.argv[1]).resolve(),sys.argv[2])
