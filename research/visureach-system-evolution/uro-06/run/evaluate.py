"""Compare exact completed URO-06 requests; publish timings without weighted score."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import argparse
import csv
import json
import sys

FIELDS=("wall_s","cpu_s","rss_mib","pss_mib","read_mib","write_mib","temp_alloc_mib")
REL_ARTS=("routes.json","measurements.json.gz","relations-receipt.json")
IDS=("checks","normalized","verification","attestation","semantic_status")
STRATEGIES=("U5","A","B","C")

def mb(n):return n/(1<<20)
def rnd(x):return round(x,4) if x is not None else None

def native(r):
    return {k:v for k,v in r["native_files"].items() if k.rsplit("/",1)[-1] in REL_ARTS}

def evaluate(data):
    historic=data/"298-U5-replay.json"
    h=json.loads(historic.read_bytes())
    check=h.get("request")
    if not check:raise ValueError("replay did not complete")
    group=defaultdict(list); series=[]
    for run in (1,2,3,4):
        for f in sorted(data.glob(f"298-r{run}-*.json")):
            d=json.loads(f.read_bytes())
            arm={"joint":"U5"}.get(d["variant"],d["variant"])
            parent=d["supervisor"]
            e=dict(strategy=arm,round=run,status=d["status"],
                wall_s=parent["wall"],cpu_s=parent["children_user"]+parent["children_sys"],
                monitor_cpu_s=parent["self_user"]+parent["self_sys"],
                cpu_pin=d["worker_affinity"],pss_mib=mb(d["peaks"]["pss"]["pss"]) if "pss" in d["peaks"] else None,
                rss_mib=mb(d["peaks"]["rss"]["rss"]) if "rss" in d["peaks"] else None,
                temp_alloc_mib=mb(max((v["allocated"] for v in d.get("disk_peaks",{}).values()),default=0)),
                load_at_start=d["load_at_start"],exact=False,trim=d.get("cause"))
            if d["status"]=="complete":
                r=d["request"]
                equal=(all(check[k]==r[k] for k in IDS) and native(check)==native(r))
                def val(k):
                    return next((x["wall"] for x in r["stages"] if x["label"]==k),None)
                e.update(exact=equal,
                         differences=[k for k in IDS if check[k]!=r[k]]+([] if native(check)==native(r) else ["raw_native"]),
                         read_mib=mb(r["task"]["read_bytes"]),write_mib=mb(r["task"]["write_bytes"]),
                         cancelled_write_mib=mb(r["task"]["cancelled_write_bytes"]),
                         rchar_mib=mb(r["task"]["rchar"]),wchar_mib=mb(r["task"]["wchar"]),
                         rel_s=val("relations"),d1_s=val("full"),dacf_s=val("dacf"),
                         roi_s=sum(x["wall"] for x in r["stages"] if x["label"]=="fine"),
                         relationship_roots=r["measurement"].get("relation_roots"),
                         full_frames=r["measurement"].get("full_frames"),
                         dacf_edges=r["measurement"].get("dacf_edges"),
                         evolution=r["measurement"].get("evolution_records"),
                         proof_pts=r["verification"]["pts"],
                         decoder_analysis=[sum(x[key] for x in r["legs"]) for key in ("decoded","emitted")],
                         decode_proof=[x["decoded"] for x in r["mcp"]["decoded"]],
                         decoder_report_threads=[x["decoder_threads"] for x in r["legs"]],
                         original_hash=r["verification"]["sha256_rgb"])
            group[arm].append(e);series.append(e)
    if any(len([r for r in group[k] if r["round"]<=3])!=3 for k in STRATEGIES):
        raise ValueError("expected three completed comparison cohorts")
    eligible={}
    for k,vs in group.items():
        vs=[r for r in vs if r["round"]<=3]
        if all(v["exact"] and all(v.get(m) is not None for m in FIELDS) for v in vs):
            eligible[k]={m:rnd(median(v[m] for v in vs)) for m in
                         (*FIELDS,"rel_s","d1_s","dacf_s","roi_s","monitor_cpu_s","rchar_mib","wchar_mib","cancelled_write_mib")}
    def front(metrics):
        ans={}
        for a,x in eligible.items():
            reducers=[b for b,y in eligible.items() if b!=a and all(y[k]<=x[k] for k in metrics)
                      and any(y[k]<x[k] for k in metrics)]
            ans[a]=reducers
        return ans
    rank=sorted(eligible,key=lambda k:eligible[k]["wall_s"])
    comparisons={side:front(("wall_s",side)) for side in ("pss_mib","cpu_s","read_mib","write_mib","temp_alloc_mib")}
    by_core={}
    by_round={}
    if "U5" in eligible:
        for arm in rank:
            if arm=="U5":continue
            by_core[arm]={m:next(r["wall_s"] for r in group["U5"] if r["cpu_pin"]==m)-
                        next(r["wall_s"] for r in group[arm] if r["cpu_pin"]==m) for m in ("1","2","3","7") if any(r["cpu_pin"]==m and r["exact"] for r in group["U5"]) and any(r["cpu_pin"]==m and r["exact"] for r in group[arm])}
            by_round[arm]={str(m):next(r["wall_s"] for r in group["U5"] if r["round"]==m)-
                        next(r["wall_s"] for r in group[arm] if r["round"]==m) for m in (1,2,3)}
    return dict(pin_matched_savings_s=by_core,round_matched_savings_s=by_round,baseline_commit="a4d4bfddc06f9798f0d14cf4dec61692d7397ffb",source_sha=h["input_sha"],evidence_rule="all six checks + ten normalized/native checks; raw relation artifacts and independent original exact",
                norm_reference=check["normalized"],series=series,medians=eligible,
                dominated_by=front(FIELDS),projected_dominated_by=comparisons,wall_rank=rank,
                disclaimer="Three complete overlapping crossover cohorts. Fourth interrupted: A completed and is shown separately, excluded from medians. Matched core coverage varies.. Median dominance is descriptive, not a population claim; physical accounting is Linux process attribution.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args()
    d=evaluate(a.source)
    a.out.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n")
    print("eligible",d["wall_rank"],"front",[k for k,v in d["dominated_by"].items() if not v])

if __name__=="__main__":main()
