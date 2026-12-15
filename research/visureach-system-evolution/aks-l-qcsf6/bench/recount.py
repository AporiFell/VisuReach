"""Validate and summarize frozen Q6 checkpoint receipts without re-running media."""
from argparse import ArgumentParser
import json
from pathlib import Path
from statistics import median

from cases import CASES,PROTOCOL

def require(ok,why):
    if not ok:
        raise ValueError(why)


def summarize(d,partial=False):
    require(d["protocol"]==PROTOCOL,"wrong protocol")
    keys=set(CASES)
    seen={r["case"] for r in d["rows"]}
    require((partial and seen<=keys or seen==keys) and seen==set(d["cases"]),"missing or unexpected cases")
    per={}
    for k in sorted(seen):
        case=CASES[k]
        allrows=[r for r in d["rows"] if r["case"]==k]
        require(len({r["repeat"] for r in allrows})==len(allrows),"duplicate repetition")
        ref=d["fixtures"][case["source"]]
        for r in allrows:
            require(r["source"]==ref["source"] and r["status"]=="UNKNOWN","incorrect source/status")
            ops=r["operations"]
            require([x["algorithm"] for x in ops]==case["order"],"operation omitted, added or reordered")
            require(r["budgets"]["discovery"]["calls"]==len(ops),"discovery ledger mismatch")
            n=int("overview" in case["order"])
            require(len(r["observed"])==n and r["budgets"]["observation"]["attempts"]==n
                    and r["budgets"]["context"]["images"]==n,"observation/context lost or unexpectedly charged")
            if n:
                proof=r["observed"][0]
                require(proof["ordinal"]==0 and proof["sha256_rgb"]==ref["first_sha256_rgb"]
                        and proof["semantic_support"]=="requires_independent_review","bad real evidence")
            require(all(r["cost"][x]>0 for x in ("wall_ns","cpu_ns","tree_rss_peak_bytes","rss_samples")),
                    "missing resource fields")
        per[k]=dict(repeats=len(allrows),source=case["source"],operations=case["order"],
                    median_wall_s=round(median(r["cost"]["wall_ns"] for r in allrows)/1e9,5),
                    median_cpu_s=round(median(r["cost"]["cpu_ns"] for r in allrows)/1e9,5),
                    median_tree_peak_mib=round(median(r["cost"]["tree_rss_peak_bytes"] for r in allrows)/(1024**2),3),
                    independent_originals=sum(len(r["observed"]) for r in allrows))
    return dict(case_count=len(per),requests=len(d["rows"]),cases=per)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("raw",type=Path)
    p.add_argument("--partial",action="store_true")
    p.add_argument("--check",type=Path)
    a=p.parse_args()
    out=summarize(json.loads(a.raw.read_bytes()),a.partial)
    if a.check:
        require(json.loads(a.check.read_bytes())==out,"changed summary")
        print(f"Verified {out['case_count']} cases, {out['requests']} requests")
    else:
        print(json.dumps(out,indent=2,sort_keys=True))
