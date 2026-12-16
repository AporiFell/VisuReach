"""Summarize recorded results, no workload execution. Latency from batch enqueue."""
from pathlib import Path
from collections import Counter
import json
from statistics import mean, median
from math import ceil


HERE=Path(__file__).resolve().parent
MIB=1<<20


def load(name):
    return json.loads((HERE/f"{name}.json").read_bytes())


def samples(rows):
    for r in rows:
        for w in r["workers"]:
            yield from w["tasks"]


def quantile(x,p):
    return sorted(x)[ceil(len(x)*p)-1]


def summarize():
    out={}
    schedule=load("schedule")
    queues={}
    for mode in ("serial","bounded","wide","classed","adaptive"):
        rows=[r for r in schedule["rows"] if r["policy"]==mode]
        jobs=[j for r in rows for j in r["jobs"].values()]
        wait=[j["wait_ns"]/1e9 for j in jobs]
        lat=[j["completion_ns"]/1e9 for j in jobs]
        wall=mean(r["wall_ns"]/1e9 for r in rows)
        queues[mode]=dict(wall=wall,cpu=mean(r["cpu_s"] for r in rows),
            admin_cpu=mean(r["supervisor_cpu_ns"]/1e9 for r in rows),
            rss=mean(r["rss_peak_bytes"]/MIB for r in rows),
            throughput=len(jobs)/len(rows)/wall,wait=mean(wait),
            wait_light=mean(r["jobs"]["light"]["wait_ns"]/1e9 for r in rows),
            wait_p95=quantile(wait,.95),p50=quantile(lat,.5),p95=quantile(lat,.95))
    out["scheduler"]=queues
    out["cancel_ms"]=schedule["cancellation"]["jobs"]["heavy1"]["signal_to_reap_ns"]/1e6
    procs={}
    for arm in ("restart","process","bounded"):
        rows=[r for r in load("processes")["rows"] if r["arm"]==arm]
        if not rows:
            continue
        tasks=list(samples(rows))
        for j in (0,1):
            assert len([t for t in tasks if t["task"]==j])==len(rows)
        second=[t for t in tasks if t["task"]==1]
        first=[t for t in tasks if t["task"]==0]
        wall=mean(r["cost"]["wall_ns"]/1e9 for r in rows)
        procs[arm]=dict(wall=wall,throughput=2/wall,cpu=mean(r["cost"]["cpu_ns"]/1e9 for r in rows),
             peak=mean(r["cost"]["peak_bytes"]/MIB for r in rows),
             idle=mean(t["idle_rss"]/MIB for t in first),
             loads=sum(t["loads"] for t in tasks)/len(rows),
             first_import=mean(t["lifecycle"]["imports_ns"]/1e9 for t in first),
             second_import=mean(t["lifecycle"].get("imports_ns",0)/1e9 for t in second),
             second_bind=mean(t["lifecycle"]["inclusive_bind_ns"]/1e9 for t in second),
             second_wall=mean(t["wall_ns"]/1e9 for t in second),
             idle_after_close=mean(r["workers"][-1]["rss_after"]/MIB for r in rows))
    out["processes"]=procs
    numeric=[]
    for r in load("numeric"):
        tasks=r["tasks"]
        checks=[c for task in tasks for c in task["rounds"]]
        counters=Counter()
        for t in tasks:
            counters.update(t["store"])
        numeric.append(dict(arm=r["arm"],rep=r["repeat"],wall=r["cost"]["wall_ns"]/1e9,
             cpu=r["cost"]["cpu_ns"]/1e9,peak=r["cost"]["tree_rss_peak_bytes"]/MIB,
             hits=counters["hits"],misses=counters["misses"],
             images=sum(t["stats"]["image_encodings"] for t in tasks),
             texts=sum(t["stats"]["text_encodings"] for t in tasks),
             decoded=sum(t["stats"]["decoded_frames"] for t in tasks),
             walked=sum(t["stats"]["frames_walked"] for t in tasks),
             exact=sum(c["exact"] for c in checks),changed=sum(c["changed"] for c in checks),
             order=sum(c["queue_changed"] for c in checks),
             winner=min(tasks[0]["rounds"][1]["coffee"],key=lambda t:t[2])[0]))
    out["numeric"]=numeric
    return out


if __name__=="__main__":
    print(json.dumps(summarize(),indent=1))
