"""Read local aggregate JSON, attribute operations without private coordinates."""
import argparse
from collections import defaultdict
import json
from pathlib import Path


def summary(path):
    v=json.loads(path.read_bytes())
    rr=v["result"]
    print(f"{path.name}: shape sources {v['info']['frames']} frames; native ordered roots {v['info']['roots']}/{v['info']['n_plan']}.")
    if rr.get("meter") is not None:
        m=rr["meter"]; by=defaultdict(lambda:[0,0,0,0.,0.])
        for s in m["sites"]:
            label=s["callee"],s["module"],s["function"],s.get("scope","unspecified")
            row=by[label]
            row[0]+=s["count"]
            row[1]+=s["norms"]
            row[2]+=s["flow_points"]
            row[3]+=(s["sample_cpu_ns"]*s["count"]/s["sample_n"])/1e9
            row[4]+=(s["sample_wall_ns"]*s["count"]/s["sample_n"])/1e9
        for k,(calls,norms,points,c,w) in sorted(by.items(),key=lambda kv:-kv[1][0]):
            print(f"{'/'.join(k)}: {calls:,} calls, {norms:,} logical norms, {points:,} LK point inputs, sampled API CPU {c:.3f}s/wall {w:.3f}s")
    if "rows" in rr:
        for a in rr["rows"]:
            phases=a["phases"] if "phases" in a else a
            if "counts" in a:
                print(f"{a['arm']}: {phases['wall_ns']/1e6:.3f}ms wall / {phases['cpu_ns']/1e6:.3f}ms CPU; root+E digest {a['seal']}.")
                continue
            print(f"{a.get('arm',a.get('cap'))}: {phases['wall_ns']/1e6:.3f}ms wall / {phases['cpu_ns']/1e6:.3f}ms CPU, "
                  f"{a.get('api_calls',a.get('norm_calls')):,} norm calls, {a['mathematical_norms']:,} logical norms, {a['lk_calls']} LK calls")
    else:
        print(f"Isolated wall {rr['wall_ns']/1e9:.3f}s, CPU {rr['cpu_ns']/1e9:.3f}s, "
              f"max RSS KiB {rr['resources_after']['rss_peak_kib']}, end PSS KiB {rr['resources_after']['smaps']['Pss']}.")
        print("Ordered root/E seal:",rr["seal"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("files",nargs="+",type=Path)
    for f in p.parse_args().files:
        summary(f)
