"""Recount the Q5 off/on matrix without media, model, or inference."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from inputs_q5 import SOURCES, ensure
from protocol import CASES


HERE = Path(__file__).resolve().parent
PHASES = ("probe", "decode", "hash", "model", "preprocess", "vision", "text", "selector")


def audit(doc):
    cases = doc["protocol"]
    ensure(cases and all(CASES[k] == value and value["suite"] == doc["suite"]
                         for k, value in cases.items()), "unknown or changed trace")
    groups = defaultdict(list)
    for r in doc["rows"]:
        case = r["case"]
        spec = cases[case]
        source = doc["fixtures"][spec["source"]]
        sec, fps, codec = SOURCES[spec["source"]]
        ensure(source["frame_count"] == sec*fps and source["codec_name"] == codec and
               source["time_base"] == "1/1000" and r["source"] == source["source"], "binding")
        steps = [w for w in spec["actions"] if "calls" in w]
        ops = [c for w in steps for c in w["calls"]]
        expected = [o["algorithm"] for o in ops]
        ensure(expected == r["calls"] and len(r["proposed"]) == len(ops), "wrong algorithm sequence")
        ensure(r["mode"] == ["parallel" if w["parallel"] else "serial" for w in steps] and
               len(r["wave_ns"]) == len(steps), "dispatch mode")
        for c, addrs in zip(ops, r["proposed"]):
            ensure(len(addrs) <= c["limit"] and all(type(i) is int and 0 <= i < sec*fps and
                   type(pts) is int and pts == i*1000//fps for i, pts in addrs), "bad address")
            ensure(bool(addrs) or c["algorithm"] == "prediloom", "missing proposals")
        budget, met = r["budget"], r["metrics"]
        discovery = budget["discovery"]
        ensure(discovery["calls"] == met["calls"] == len(expected) and
               discovery["candidates"] == sum(o["limit"] for o in ops), "discovery cost")
        ensure(all(v <= budget["limits"][k] for k, v in discovery.items()), "budget overrun")
        ensure(budget["context"]["bytes"] <= budget["limits"]["context_bytes"], "context")
        n = int("overview" in expected)
        ensure(r["verified"] == len(r["facts"]) == budget["observation"]["attempts"] ==
               budget["context"]["images"] == met["inspections"] == n, "observation budget")
        if n:
            proof, = r["facts"]
            ensure(proof == dict(ordinal=0, pts=0, sha256_rgb=source["first_sha256_rgb"],
                                 time_base=source["time_base"], semantic_support="requires_independent_review")
                   and r["mcp"]["originals"] == r["mcp"]["opens"] == 1, "bad original")
        st = r["stats"]
        ensure(st["locator_calls"] == len(ops)-n and st["hash_checks"] == 2*(len(ops)-n),
               "missing source rechecks")
        ensure(st["clock_frames"] == st["probes"]*sec*fps and
               st["probes"] + st["clock_hits"] == len(ops)-n-expected.count("prediloom"),
               "unexpected clock work")
        ensure(st["decoded_frames"] == st["rgb_misses"] and
               st["decoded_frames"] <= st["frames_walked"] <= st["decoder_starts"]*sec*fps,
               "unexpected decode work")
        ensure(st["rgb_bytes"] <= spec["capacity"], "RGB capacity")
        if not r["reuse"]:
            ensure(all(st[x] == 0 for x in ("clock_hits", "rgb_hits", "feature_hits")), "off hit")
        semantic_calls = sum(x in ("aks", "qcsf", "events") for x in expected)
        ensure(st["feature_misses"] == st["image_encodings"] and
               st["model_loads"] == (min(semantic_calls,1) if r["reuse"] else semantic_calls)
               and st["selector_starts"] == expected.count("aks"), "semantic counters")
        cost = r["cost"]
        ensure(cost["wall_ns"] >= met["runtime_ns"] >= met["schedule_ns"] > 0 and
               cost["cpu_ns"] > 0 and cost["tree_rss_peak_bytes"] > 0 and cost["rss_samples"] > 0,
               "invalid resource receipt")
        ensure(type(r["reuse"]) is bool and type(r["rep"]) is int, "pair ID")
        groups[case].append(r)
    ensure(set(groups) == set(cases), "case dropped")
    for name, rows in groups.items():
        ensure(len(rows) >= 4 and len(rows) % 2 == 0, "incomplete pairs")
        reps = len(rows)//2
        ensure({(r["rep"],r["reuse"]) for r in rows} ==
               {(i,b) for i in range(reps) for b in (False,True)}, "missing arm")
        for key in ("source", "output_sha256", "calls", "proposed", "facts", "mode"):
            ensure(all(r[key] == rows[0][key] for r in rows), f"{name}: changed {key}")
        ordered = sorted(rows, key=lambda r: (r["rep"],r["position"]))
        for i in range(reps):
            a,b = ordered[2*i:2*i+2]
            ensure((a["position"],b["position"]) == (0,1) and a["reuse"] != b["reuse"]
                   and (not i or a["reuse"] != ordered[2*i-2]["reuse"]), "order not reversed")
    return groups


def arm(rows):
    def med(fn, scale=1):
        return round(median([fn(r)/scale for r in rows]), 3)

    out = {k: med(lambda r:r["stats"][k]) for k in (
           "probes", "decoder_starts", "clock_hits", "clock_frames", "frames_walked",
           "decoded_frames", "rgb_hits", "rgb_misses", "image_encodings", "feature_hits",
           "field_pairs", "model_loads", "selector_starts", "text_encodings", "pair_calls",
           "wire_bytes", "read_bytes", "diagnostic_bytes")}
    for k in ("wall", "cpu", "monitor_cpu", "sample_max_gap"):
        out[k+"_ms"] = med(lambda r:r["cost"][k+"_ns"],1e6)
    for k in PHASES:
        out[k+"_ms"] = med(lambda r:r["stats"].get(k+"_ns",0),1e6)
    out.update(tree_mib=med(lambda r:r["cost"]["tree_rss_peak_bytes"],2**20),
               direct_starts=med(lambda r:sum(r["starts_python_direct"].values())),
               seen_processes=med(lambda r:sum(r["cost"]["observed_processes"].values())),
               context_bytes=med(lambda r:r["budget"]["context"]["bytes"]),
               audit_bytes=med(lambda r:r["audit_bytes"]),
               audit_serialize_ms=med(lambda r:r["encode_ns"],1e6),
               verify_ms=med(lambda r:r["metrics"]["verify_ns"],1e6),
               dispatch_ms=[med(lambda r:r["wave_ns"][i],1e6) for i in range(len(rows[0]["wave_ns"]))])
    # Serial RLock in this build: these adapter regions do not overlap.
    # This residual *overestimates* any remaining in-schedule ranking budget.
    def schedule_residual(row):
        return row["metrics"]["schedule_ns"]-sum(row["stats"].get(k+"_ns",0) for k in PHASES)
    ensure(all(schedule_residual(r) >= 0 for r in rows), "overlapping clocks")
    out["unattributed_dispatch_ms"] = med(schedule_residual,1e6)
    return out


def summarize(records):
    table, known = {}, {}
    for doc in records:
        groups = audit(doc)
        for name, rows in groups.items():
            ensure(name not in table, "duplicate case")
            off, on = (sorted((r for r in rows if r["reuse"] == flag), key=lambda r:r["rep"])
                       for flag in (False,True))
            diffs = [round((a["cost"]["wall_ns"] - b["cost"]["wall_ns"])/1e6,3)
                     for a,b in zip(off,on,strict=True)]
            table[name] = dict(off=arm(off), on=arm(on), paired_wall_savings_ms=diffs,
                               saved_faster_pairs=sum(d>0 for d in diffs))
            known[name] = rows[0]["proposed"]
    for key in ("parallel", "tiny"):
        if key in known and "joint" in known:
            ensure(known[key] == known["joint"], "different address order after pressure")
    return table


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=HERE/"raw")
    p.add_argument("--check", type=Path)
    p.add_argument("--partial", action="store_true", help="allow a subset of cases")
    args = p.parse_args()
    packets = [json.loads(f.read_bytes()) for f in sorted(args.raw.glob("*.json"))]
    result = summarize(packets)
    ensure(result and (args.partial or result.keys() == CASES.keys()), "missing cases")
    if args.check:
        ensure(json.loads(args.check.read_bytes()) == result, "changed summary")
        print(f"Verified {len(result)} cells and {sum(len(d['rows']) for d in packets)} requests")
    else:
        print(json.dumps(result, sort_keys=True, indent=2))
