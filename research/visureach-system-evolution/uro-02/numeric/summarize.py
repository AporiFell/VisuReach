"""Produce compact, deterministic comparison receipts + measured per-process costs."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from statistics import median


def wire(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()


def digest(obj):
    return sha256(wire(obj)).hexdigest()


def strip(out):
    return {k: v for k, v in out.items() if k != "metrics"}


def scores(out):
    return {(row["ordinal"], row["pts"], key): value["cosine"]
            for row in out["candidates"] for key, value in row["matches"].items()}


def queues(out):
    return [[i for _, i in sorted((n["rank"], c["ordinal"]) for c in out["candidates"]
             for n in c["nominations"] if n["dimension"] == q)] for q in out["fields"]]


def compare(x, ref):
    a, b = scores(x), scores(ref)
    assert a.keys() == b.keys() and x["support"] == ref["support"]
    assert x["binding"] == ref["binding"] and x["status"] == ref["status"] == "UNKNOWN"
    assert x["proposal_only"] and ref["proposal_only"]
    if x["binding"]["algorithm"] == "qcsf":
        assert len(a) == len(x["fields"]) * len(x["support"])
    row = dict(output=digest(strip(x)), field=x["field_sha256"],
               exact=wire(strip(x)) == wire(strip(ref)),
               scores=len(a), changed=sum(a[k] != b[k] for k in a),
               max_delta=max((abs(a[k] - b[k]) for k in a), default=0),
               queue_changed=queues(x) != queues(ref),
               vision=x["metrics"].get("image_encodings", 0),
               text=x["metrics"].get("text_encodings", 0))
    if len(x["support"]) == 17:
        row["coffee"] = [[c["ordinal"], c["matches"]["q1"]["cosine"], c["matches"]["q1"]["rank"]]
                         for c in x["candidates"] if c["ordinal"] in (91, 196)]
    return row


def report(folder):
    result = {}
    for case in ("photo", "short", "text", "evict"):
        def read(rep, arm):
            return json.loads((folder / f"{case}-{rep}-{arm}.json").read_bytes())

        ref = read(0, "cold")
        result[case] = dict(source=ref["source"], feature_bytes=ref["feature_bytes"],
                           supports=[out["support"] for out in ref["outputs"]], arms={})
        for arm in ("cold", "stock", "strict"):
            runs = [read(i, arm) for i in range(2)]
            receipts, comparisons = [], []
            for run in runs:
                assert run["source"] == ref["source"] and run["feature_bytes"] == ref["feature_bytes"]
                assert run["case"] == case and run["arm"] == arm
                rows = [compare(x, r) for x, r in zip(run["outputs"], ref["outputs"], strict=True)]
                comparisons.append(rows)
                receipts.append(dict(cost=run["cost"], stats=run["stats"],
                    output=digest([strip(x) for x in run["outputs"]])))
            # No lossy pooling of divergent runs. Abort and investigate if they differ.
            assert comparisons[0] == comparisons[1] and receipts[0]["output"] == receipts[1]["output"]
            rows = comparisons[0]
            result[case]["arms"][arm] = dict(runs=receipts, rounds=rows)
            print(case, arm, "exact", sum(r["exact"] for r in rows), "/", len(rows),
                  "changed", sum(r["changed"] for r in rows), "/", sum(r["scores"] for r in rows),
                  "max", max(r["max_delta"] for r in rows),
                  "medians", *[round(median(r["cost"][metric] for r in receipts) / scale, 3)
                              for metric, scale in (("wall_ns", 1e9), ("cpu_ns", 1e9),
                                                    ("tree_rss_peak_bytes", 1 << 20))])
    return result


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(json.dumps(report(Path(sys.argv[1])), indent=1) + "\n")
