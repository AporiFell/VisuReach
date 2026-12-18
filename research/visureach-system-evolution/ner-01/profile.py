"""Recompute per-request stage shares from immutable URO receipts, not fresh timing."""
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent.parent
def shares(wall,cpu,w,c):
    return dict(wall_s=w,cpu_s=c,wall_share=w/wall,cpu_share=c/cpu,
                ideal_wall_speedup=(wall/(wall-w) if w<wall else None))

def p8():
    for row in map(json.loads,(BASE/"uro-08/results/diagnosis.jsonl").read_text().splitlines()):
        assert row["status"]=="complete" and row["matches"] is True
        wall,cpu=row["wall"],row["cpu"]
        stages={}
        for n in row["stages"]:
            stage=stages.setdefault(n["label"],[0,0])
            stage[0]+=n["wall"]
            stage[1]+=n["cpu"]
        p=row["phases"]
        names=[k[:-5] for k in p if k.endswith("_wall")]
        phases={k:shares(wall,cpu,p[k+"_wall"],p[k+"_cpu"]) for k in names}
        yield dict(recipe=row["recipe"],wall=wall,cpu=cpu,monitor_cpu=row["monitor"],
          complete_dispatch={k:shares(wall,cpu,w,c) for k,(w,c) in stages.items()},
          phases_not_additive_to_dispatch=phases,ordered_roots=row["counts"]["relation_roots"])

def p5():
    row=json.loads((BASE/"uro-05/results/298-profile.json").read_bytes())
    assert row["status"]=="complete"
    p=row["supervisor"]
    wall,cpu=p["wall"],sum(p[k] for k in ("children_sys","children_user"))
    timers=row["profile"]["timers"]
    keys=("E_build_arm","E_witness_tracking","R0_geometry","groups","gzip_write","json_write",
          "pair_plan","paired_spatial","routes_parse","source_tracks","reference_fit",
          "route_serialize_links","original_delivery","independent_verify")
    stages={k:shares(wall,cpu,timers[k]["wall"],sum(timers[k][part]
            for part in ("self_user","self_sys","children_user","children_sys"))) for k in keys}
    wraps=row["profile"]["native_calls"]
    selected={k:{"calls":x[0],"current_thread_seconds":x[1]*1e-9,
                 "request_cpu_share_accounted":x[1]*1e-9/cpu}
              for k,x in wraps.items()}
    complete={}
    for n in row["request"]["stages"]:
        a=complete.setdefault(n["label"],[0,0])
        a[0]+=n["wall"]
        a[1]+=n["cpu"]
    return dict(wall=wall,child_cpu=cpu,monitor_cpu=p["self_user"]+p["self_sys"],
                complete_dispatch={k:shares(wall,cpu,w,c) for k,(w,c) in complete.items()},
                inclusive_diagnostics=stages,selected_native_api_intervals_not_exclusive=selected)

if __name__=="__main__":
    print(json.dumps(dict(frozen_uro8_controls=list(p8()),historical_uro5_profile_only=p5()),
                     indent=2))
