"""Recount the immutable baseline and the fresh hotspot experiment."""
import json
from pathlib import Path
from statistics import median

HERE=Path(__file__).resolve().parent

def pct(duration, wall):
    return round(100*duration/wall, 5)

def budgets(p):
    rows=[]
    for r in json.loads(Path(p).read_text())["rows"]:
        if r["case"] not in {"composed","warm_semantic"} or r.get("arm")=="diagnostic":
            continue
        t=r["telemetry"]
        a=t["adapters"]
        e=t["extensions"]
        w=r["cost"]["wall_ns"]
        select=a.get("selector_ns",0)
        assert 0<=select<w and r["status"]=="UNKNOWN"
        # Each headline component is inclusive of all of its dependencies.
        # These are separate upper bounds, not additive or promises.
        components = dict(selector=select, clip_constructor=a.get("model_ns",0),
                          clip_image=a.get("vision_ns",0), clip_text=a.get("text_ns",0),
                          relations=e.get("relations_call_ns",0), full_index=e.get("full_ns",0),
                          original_overview=e.get("overview_call_ns",0))
        rows.append(dict(case=r["case"],repeat=r.get("repeat"),wall_s=round(w/1e9,6),
                         percent={k:pct(v,w) for k,v in components.items()},
                         selector_absolute_ms=round(select/1e6,3),
                         selector_ideal_x=round(w/(w-select),7)))
    return rows

if __name__=="__main__":
    original=HERE.parents[1]/"aks-l-qcsf6"/"bench"/"baseline.json"
    fresh=HERE/"results.json"
    j=json.loads(fresh.read_text())
    diagnostic=[]
    for r in j["rows"]:
        if r["arm"] != "diagnostic":
            continue
        p=r["profile"]
        diagnostic.append(dict(case=r["case"],main_thread_s=round(p["profiled_thread_cpu_s"],6),
                               audited_target_self_ms=round(p["candidate_self_sum_s"]*1000,4),
                               optional_rust_calls=p["q6_optional_rust_kernel_calls"],
                               target_functions=len(p["candidate_self_times"])))
    print(json.dumps(dict(historical=budgets(original),fresh=budgets(fresh),diagnostic=diagnostic),indent=2))
