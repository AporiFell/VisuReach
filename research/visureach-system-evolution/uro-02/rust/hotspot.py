"""Real Q6 request hotspot diagnostics; no production substitution or Rust speed claim."""
import argparse
import cProfile
import importlib
import json
import os
from pathlib import Path
import pstats
import re
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
VSE = HERE.parents[1]
sys.path[:0] = [str(VSE/"aks-l-qcsf6"/"bench"), str(VSE/"aks-l-qcsf5"/"bench")]
from inputs_q5 import prepare
from process_meter import launch
worker = importlib.import_module("worker")

# Exact self-time of candidate functions only. This is a diagnostic subset,
# not inclusive upper bounds for an entire redesign.
PORTABLE = {
    "aks_l.py": {"validate", "broad", "refine", "runs", "locate", "wire", "digest"},
    "sampling.py": {"_validate", "equal", "extend", "plan", "gaps"},
    "host.py": {"_addresses", "_size"},
    "relations.py": {"comparison_plan", "build_evolution"},
    "indexing.py": {"plan_dacf_gap"},
}
# Retain filename for research source and package, redact all absolute paths.
def label(path, line, name):
    if os.path.isabs(path):
        txt = path.replace(os.sep, "/")
        for marker in ("/research/visureach-system-evolution/", "/site-packages/"):
            if marker in txt:
                return txt.split(marker, 1)[1] + ":" + str(line) + ":" + name
        return Path(path).name + ":" + str(line) + ":" + name
    clean = re.sub(r"0x[0-9a-fA-F]+", "<process-address>", name)
    return Path(path).name + ":" + str(line) + ":" + clean


def one():
    packet = json.load(sys.stdin)
    instrumented = packet.pop("instrumented")
    if not instrumented:
        print(json.dumps(worker.child(packet), sort_keys=True))
        return
    p = cProfile.Profile(timer=time.thread_time)
    answer = p.runcall(worker.child, packet)
    s = pstats.Stats(p)
    candidates = {}
    rows = []
    for (path, line, name),(primitive,total,self_s,inc_s,_) in s.stats.items():
        key = label(path,line,name)
        rows.append((self_s,total,inc_s,key))
        if any(x in path for x in ("/aks-l-qcsf/", "/aks-l-qcsf5/", "/evidenweft_runtime/")) and name in PORTABLE.get(Path(path).name, ()):
            candidates[key] = {"self_thread_cpu_s":self_s,"calls":total,"inclusive_thread_cpu_s":inc_s}
    answer["profile"] = {
        "profiled_thread_cpu_s":s.total_tt,
        "q6_optional_rust_kernel_calls":sum(total for (path,line,name),(_,total,_,_,_) in s.stats.items()
            if path.endswith("/aks-l-qcsf6/checkpoint.py") and name=="kernel"),
        "instrumented_not_for_latency":True,
        "candidate_self_times":candidates,
        "candidate_self_sum_s":sum(v["self_thread_cpu_s"] for v in candidates.values()),
        "top_self":sorted(rows,reverse=True)[:25],
    }
    print(json.dumps(answer,sort_keys=True))


def parity(a,b):
    keys = ("case","observed","source","status")
    if any(a[k]!=b[k] for k in keys):
        raise ValueError("changed source, status or observation")
    for row in (a,b):
        if row["budgets"]["discovery"]["calls"]!=len(row["operations"]):
            raise ValueError("discovery ledger not honored")
    def signature(r):
        return [(v["algorithm"],v["status"],v["eligible"],v["result_keys"]) for v in r["operations"]]
    if signature(a)!=signature(b):
        raise ValueError("changed ordered operation signature")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("ew","pl","aks","weights"):
        p.add_argument("--"+key,required=True,type=lambda x:str(Path(x).resolve()))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    pin={k:getattr(a,k) for k in ("ew","pl","aks","weights")}
    rows=[]
    with tempfile.TemporaryDirectory(prefix="uro2-hotspots-") as t:
        folder=Path(t)
        video, fixture = prepare("short",folder)
        for i, case in enumerate(("composed","warm_semantic")):
            earlier = None
            for instrumented in ((False,True) if i==0 else (True,False)):
                packet = dict(pin,protocol=worker.PROTOCOL,case=case,video=str(video),
                              source=fixture["source"],first_sha256_rgb=fixture["first_sha256_rgb"],
                              instrumented=instrumented)
                row=launch(HERE/"hotspot.py",packet,timeout_s=420)
                row["arm"]="diagnostic" if instrumented else "request"
                if earlier is not None:
                    parity(earlier,row)
                else:
                    earlier=row
                rows.append(row)
                print(case,row["arm"],round(row["cost"]["wall_ns"]/1e9,3),file=sys.stderr,flush=True)
    with a.output.open("x") as h:
        json.dump(dict(baseline="960f806af62e8410dd8e60a48c29f384caa1001d",fixture=fixture,
                       timer="thread_time: current Python thread only; no children/BLAS worker CPU",rows=rows),
                  h,indent=2,sort_keys=True)
        h.write("\n")


if __name__=="__main__":
    if len(sys.argv)==1:
        one()
    else:
        main()
