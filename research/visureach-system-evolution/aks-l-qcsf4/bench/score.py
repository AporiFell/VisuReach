"""Score frozen task outputs and resource receipts, independent of model access."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from statistics import median

from experiment import (ARMS, HERE, K, NAMES, TASKS, adapters, allocate, check, digest,
                        expand, fixed, observables, pinned, project, read_plan)


def hits(labels, ordinals):
    return {f"{q}:{lo}-{hi}" for q, lo, hi, _, _ in labels
            if any(lo <= n < hi for n in ordinals)}


def audit_row(row, code, arm, p, r, actions):
    check((row["code"], row["arm"], row["target"]) == (code, arm, p["target"]), "key")
    check(row["source"] == r["request"]["sha256"] and row["support"] == r["support_sha256"],
          "source/support")
    expected = [q["hypothesis"] for q in r["request"]["queries"]]
    check(row["alternatives"] == expected and row["proposed_rejections"] == [] and
          row["status"] == "UNKNOWN", "claim scope")
    script = actions if arm == "C*" else fixed(code, arm)
    check([w["action"] for w in row["decisions"]] == [expand(w, p) for w in script],
          "changed action")
    commands = [c for w in row["decisions"] for c in w["action"].get("calls", [])]
    check(len(commands) == len(row["calls"]) <= 5, "call cap")
    for w in row["decisions"][:-1]:
        check(w["execution"] == ("parallel" if w["action"]["parallel"] else "serial"),
              "changed mode")
    pool = {i: pts for i, pts, *_ in r["measured"]}
    qs = []
    for a, c in zip(commands, row["calls"]):
        check((c["name"], c["q"]) == (a["algorithm"], a["query"]) and a["limit"] == K and
              c["status"] == "UNKNOWN", "changed locator")
        check(len(c["eligible"]) == len(set(c["eligible"])) == K and
              not set(c["eligible"]) & set(c["excluded"]) and
              (set(c["eligible"]) | set(c["excluded"])) <= set(pool), "queue isolation")
        if c["name"] in ("peaks", "events", "delta"):
            vote = adapters.q3.propose(adapters.q3.authorize_record(r, c["q"], K), r,
                                       {"peaks":"A", "events":"B", "delta":"C"}[c["name"]])
            check(c["eligible"] == list(vote.order) and c["excluded"] == sorted(vote.exclude),
                  "Q3 replay mismatch")
        qs.append(c["eligible"])
    check(row["output"] == allocate(qs) and len(row["output"]) == K and
          row["pts"] == [pool[i] for i in row["output"]], "final budget/support")
    return qs


def chain(rows, arm, codes):
    """Frozen role-specific supports, strict temporal order, no identity inference."""
    prev = -1
    path = []
    for code, j in codes:
        role = rows[code + "/" + arm]
        labels = [v for v in pinned(TASKS[code][0])["labels"] if v[0] == role["target"]]
        _, lo, hi, _, _ = labels[j]
        nxt = min((i for i in role["output"] if lo <= i < hi and i > prev), default=None)
        if nxt is None:
            return {"complete": False, "prefix": path, "first_gap": [code, j]}
        path.append(nxt)
        prev = nxt
    return {"complete": True, "prefix": path}


def score(rows, blocked, times, native):
    check(len(blocked) == len(TASKS) and all(r == dict(task=code, status="BLOCKED",
          reason="no_provider", calls=0) for code, r in zip(TASKS, blocked)), "null C")
    check(set(rows) == {k+"/"+a for k in TASKS for a in ARMS}, "matrix")
    reps, n = divmod(len(times), len(rows))
    check(n == 0 and reps >= 2 and {(t["key"], t["rep"]) for t in times} ==
          {(key, i) for key in rows for i in range(reps)}, "timing count")
    check(digest(native) == "0ab77c49c6348bba736722d602c3bca999c0bd4666d5c7672190a6e39308f6a8",
          "changed manual trace")
    out = {"tasks": len(TASKS), "independent_online_C": "BLOCKED",
           "model_loads": 0, "encodings": 0, "decodes_in_matrix": 0, "arms": {}}
    data = {k: project(k) for k in TASKS}
    rotation = [0] * 5
    waves = Counter()
    wave_diff = {}
    history = [pinned(c)["cost"]["locator"] for c in dict.fromkeys(c for c, _ in TASKS.values())]
    out["historical_Q3_only"] = {k: sum(r[k] for r in history)
                                for k in ("model_loads", "image_encodings", "decoded_frames")}
    out["historical_Q3_only"]["frame_query_pairs"] = sum(p["support"] for _, p in data.values())
    for arm in ARMS:
        ctr = Counter()
        by_source = {}
        by_locator = Counter()
        per_task = {}
        for code, (r, p) in data.items():
            source = TASKS[code][0]
            row = rows[code + "/" + arm]
            qs = audit_row(row, code, arm, p, r, native[code])
            if arm == "D+":
                check(observables(row) == observables(rows[code+"/D"]), "parallel drift")
            labels = [x for x in pinned(source)["labels"] if x[0] == p["target"]]
            found = hits(labels, row["output"])
            known = hits(labels, [x[0] for x in r["measured"]])
            check(found <= known, "impossible hit")
            per_task[code] = dict(hit=sorted(found), total=len(labels), reachable=len(known))
            part = by_source.setdefault(source, [0, 0])
            part[0] += len(found)
            part[1] += len(labels)
            unbounded = {i for q in qs for i in q}
            if arm == "C*":
                n = len(row["decisions"][0]["action"]["calls"])
                initial = hits(labels, qs[0])
                first = hits(labels, allocate(qs[:n]))
                after = hits(labels, unbounded)
                waves.update(first_call_hits=len(initial), first_wave_hits=len(first),
                             first_wave_calls=n, final_hits=len(found), second_wave_tasks=int(n < len(qs)),
                             new_uncapped_vs_first_call=len(after - initial))
                if initial != first or first != found:
                    wave_diff[code] = dict(first_call=sorted(initial), first_wave=sorted(first),
                                           final=sorted(found))
            ctr.update(calls=len(qs), selected=len(row["output"]), coverage=len(found),
                       pre_cap_hits=len(hits(labels, unbounded)), pre_cap_distinct=len(unbounded),
                       brackets=len(labels), reachable=len(known), tasks_with_labels=int(bool(labels)),
                       complete=int(bool(labels) and len(found) == len(labels)),
                       any_hit=int(bool(found)), unanswered=int(row["status"] == "UNKNOWN"),
                       parallel=sum(w.get("execution") == "parallel" for w in row["decisions"]),
                       full_tasks_within_support=int(bool(known) and len(found) == len(known)))
            by_locator.update(c["name"] for c in row["calls"])
            for j in range(len(qs)):
                alt = allocate(qs[:j] + qs[j+1:])
                ctr["unchanged_if_omitted"] += int(alt == row["output"])
                ctr["unchanged_hit_set_if_omitted"] += int(hits(labels, alt) == found and bool(labels))
                ctr["calls_on_labeled_tasks"] += int(bool(labels))
            if arm == "D":
                for j in range(len(NAMES)):
                    rotation[j] += len(hits(labels, allocate(qs[j:] + qs[:j])))
        samples = [t for t in times if t["key"].split("/")[1] == arm]
        def med(field, scale=1):
            return round(median(t[field] for t in samples) * scale, 3)
        out["arms"][arm] = dict(
            totals=dict(ctr), by_case=by_source, per_task=per_task, calls_by_name=dict(by_locator),
            chain_apollo=chain(rows, arm, [("T01", 0), ("T02", 0), ("T03", 0), ("T04", 0)]),
            chain_greenland=chain(rows, arm, [("T21", 0), ("T21", 1), ("T22", 0),
                                                ("T23", 0), ("T24", 0)]),
            medians=dict(request_ms=med("process_ns", 1e-6), cpu_ms=med("process_cpu_s", 1e3),
                         worker_ms=med("worker_ns", 1e-6), engine_ms=med("engine_ns", 1e-6),
                         dispatch_ms=med("schedule_ns", 1e-6), host_kib=med("self_hwm_kib"),
                         max_child_kib=med("child_hwm_kib")),
            max_host_kib=max(t["self_hwm_kib"] for t in samples),
            max_child_kib=max(t["child_hwm_kib"] for t in samples))
    out["D_rotation_coverage"] = rotation
    out["C_star_posthoc"] = dict(counts=dict(waves), changed_tasks=wave_diff)
    paired = {(t["key"], t["rep"]): t["process_ns"] for t in times}
    differences = [paired[k + "/D+", i] - paired[k + "/D", i] for k in TASKS for i in range(reps)]
    out["parallel_minus_serial"] = dict(pairs=len(differences),
                                         faster=sum(x < 0 for x in differences),
                                         median_ms=round(median(differences)*1e-6, 3))
    return out


def proof(rows, data):
    check(set(data) == set(ARMS), "MCP control missing")
    labels = [x for x in pinned(TASKS["T13"][0])["labels"] if x[0] == "cat"]
    summary, roots = {}, {}
    for arm, sample in data.items():
        row = rows["T13/"+arm]
        check(sample["result_sha"] == digest(row), "MCP plan changed")
        audit = sample["audit"]
        check(audit["source"] == row["source"] and audit["stream"] == 0 and
              audit["time_base"] == [1, 1000] and audit["rejected"] ==
              ["outside_allowed_root", "no_goal", "unobserved_pts", "diagnostic_token_not_evidence"],
              "MCP evidence safeguards changed")
        frames = audit["verified"]
        check([(v["ordinal"], v["pts"]) for v in frames] == list(zip(row["output"], row["pts"])),
              "verification address mismatch")
        for v in frames:
            old = roots.setdefault(v["ordinal"], v["rgb_sha256"])
            check(old == v["rgb_sha256"] and len(old) == 64, "RGB disagreement")
        cost = sample["cost"]
        summary[arm] = dict(verified=len(frames), bracket_hits=len(hits(labels, row["output"])),
                            wall_s=round(cost["process_ns"]*1e-9, 3),
                            mcp_control_s=round(audit["wall_ns"]*1e-9, 3),
                            cpu_s=round(cost["process_cpu_s"], 3), host_kib=cost["self_hwm_kib"],
                            max_child_kib=cost["child_hwm_kib"])
    return dict(unique_addresses=len(roots), arms=summary)


def load(folder, filename):
    return json.loads((folder / filename).read_text())


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--raw", type=Path, default=HERE / "raw")
    ap.add_argument("--skip-mcp", action="store_true")
    ap.add_argument("--check", type=Path)
    args = ap.parse_args()
    rows = load(args.raw, "rows.json")
    summary = score(rows, load(args.raw, "blocked.json"), load(args.raw, "costs.json"),
                    read_plan(HERE/"native.json"))
    if not args.skip_mcp:
        summary["T13_mcp"] = proof(rows, load(args.raw, "mcp.json"))
    if args.check:
        check(summary == json.loads(args.check.read_text()), "summary mismatch")
        print("ok: all experimental rows, scope, costs and score summary")
    else:
        print(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
