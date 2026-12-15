"""Check the public, path-free replay summary and render observed medians from its samples."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import sys


def validate(data):
    groups = defaultdict(dict)
    for values in data["samples"]:
        row = dict(zip(data["fields"], values, strict=True))
        key = (row["mode"], row["arm"], row["cache"])
        group = groups[key]
        if (row["round"] in group or
                row["launches"] != sum(data["processes"]["/".join(key)].values()) or
                not 0 < row["delivery_ms"] <= row["verified_ms"] <= row["total_ms"] or
                not 0 < row["index_bytes"] <= row["cache_bytes"] or
                min(row["cpu_ms"], row["maxrss_kib"]) <= 0):
            raise ValueError(key)
        group[row["round"]] = row

    rounds = set(range(1, 1 + max(groups["stop", "audit", "empty"])))
    expected = {(m, a, c) for m in ("direct", "stop", "full")
                for a in ("audit", "candidate", "eager", "capability", "domain")
                for c in ("empty", "restart") if m != "direct" or a in ("audit", "candidate")}
    if set(groups) != expected or any(set(g) != rounds for g in groups.values()):
        raise ValueError("unbalanced sample")
    rq = data["requests"]
    if rq["stop"] != rq["full"][:len(rq["stop"])] or rq["direct"] != rq["stop"][:2] + rq["stop"][3:]:
        raise ValueError("request prefix mismatch")
    a, b, c = (data["state"][m] for m in ("direct", "stop", "full"))
    if (a["pixels"] != b["pixels"] or len(a["pixels"]) != 1 or len(c["pixels"]) != 8 or
            c["pixels"]["5750"] != b["pixels"]["5750"] or c["caption"] != b["caption"] or
            a["initial"] != b["initial"] or b["initial"] != c["initial"] or
            b["initial"]["first"] != "unknown" or b["initial"]["exists"] != "present" or
            c["after"]["earliest_seen"] != 5250 or c["after"]["first"] != "first" or c["after"]["gaps"]):
        raise ValueError("evidence mismatch")
    return groups


def report(data):
    groups = validate(data)
    print("mode arm cache", *data["fields"][4:], "total_range")
    for key, group in groups.items():
        rows = list(group.values())
        total = [r["total_ms"] for r in rows]
        print(*key, *(round(median(r[k] for r in rows), 2) if rows[0][k] is not None else "-"
                      for k in data["fields"][4:]), min(total), max(total))
    for mode in ("direct", "stop", "full"):
        for cache in ("empty", "restart"):
            a, b = [groups[mode, arm, cache] for arm in ("audit", "candidate")]
            for metric in ("total_ms", "cpu_ms"):
                differences = [round(b[i][metric] - a[i][metric], 2) for i in sorted(a)]
                print(mode, cache, metric, "candidate - audit", differences)


if __name__ == "__main__":
    report(json.loads(Path(sys.argv[1]).read_text()))
