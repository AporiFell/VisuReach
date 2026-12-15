"""Recompute optimistic same-route bounds; no projections across runs."""
from argparse import ArgumentParser
import json
from pathlib import Path


def bounds(data):
    out=[]
    for r in data["rows"]:
        if not r["reuse"]:
            continue
        w=r["cost"]["wall_ns"]
        m=r["stats"]
        # The fixed full trace has serial waves; first wave is overview/MCP open.
        if not (r["calls"][0]=="overview" and set(r["mode"])=={"serial"} and w>0):
            raise ValueError("resource bound applies only to the serial integrated trajectory")
        phases={k:v for k,v in m.items() if k in
                {"model_ns","vision_ns","preprocess_ns","probe_ns","decode_ns",
                 "selector_ns","hash_ns","text_ns"}}
        phases.update(mcp_open_and_overview_ns=r["wave_ns"][0],verify_ns=r["metrics"]["verify_ns"])
        row=dict(rep=r["rep"],full_seconds=round(w/1e9,6))
        row["hypothetical_zero_work"]={k:dict(seconds=round(v/1e9,6),
                share_pct=round(100*v/w,3),
                ideal_max_speedup=round(w/(w-v),4)) for k,v in phases.items() if 0<=v<w}
        out.append(row)
    return dict(method="Independent Amdahl ceilings for individual non-overlapping-within-stage times, not additive savings; data are two serial warm-in-task B runs from cold worker. Host monitoring overhead not removed. No authorization, source recheck or verification may be dropped.",rows=out)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("raw",type=Path,nargs="?",default=Path(__file__).parent/"bench/raw/full.json")
    a=p.parse_args()
    print(json.dumps(bounds(json.loads(a.raw.read_bytes())),indent=2))
