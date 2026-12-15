"""No model, media or ML dependencies: verify the saved experiment accounting."""
from pathlib import Path
import json
import sys

from run import ARMS, CASES, SOURCES, plan, digest, require, wire


def verify(path):
    data = json.loads(path.read_text())
    arms, case = data["arms"], data["case"]
    require(set(arms) == set(ARMS) == set(data["order"]), "incomplete arms")
    src, sizes, groups = CASES[case]
    digest_source, _, stop = SOURCES[src]
    eligible = 3601 if src == "apollo" else stop
    pairs = sum(n*len(g) for n, g in zip(sizes, groups, strict=True))
    for arm in ARMS:
        row = arms[arm]
        calls, t, delta = row["calls"], row["total"], row["vs_grouped"]
        require(case == row["case"] and row["arm"] == arm, "case mismatch")
        reqs = list(plan(case, arm))
        cold = arm in ("independent", "grouped")
        loads = len(reqs) if cold else 1
        # All grids in this matrix repeat, except for one exactly nested 16 -> 32 grid.
        encodes = sum(req["budget"]["broad"] for _, req in reqs) if cold else max(sizes)
        texts = [q["text"] for _, req in reqs for q in req["queries"]]
        expected_hits = sum(req["budget"]["broad"] for _, req in reqs)-encodes
        require(t["model_loads"] == t["probes"] == loads
                and t["probe_frame_records"] == eligible*loads
                and t["clock_hits"] == len(reqs)-loads
                and t["text_encodings"] == (len(texts) if cold else len(set(texts)))
                and t["text_hits"] == len(texts)-t["text_encodings"]
                and t["image_encodings"] == t["decoded_frames"] == t["feature_misses"] == encodes
                and t["feature_hits"] == expected_hits and not t["feature_evictions"],
                f"unexpected work: {case}/{arm}")
        for key in ("feature_hits", "feature_misses", "decoded_frames", "image_encodings",
                    "text_encodings", "model_loads", "probes", "clock_hits"):
            require(t[key] == sum(c["stats"][key] for c in calls), "counter mismatch: "+key)
        for key in ("request_bytes", "reply_bytes", "field_bytes"):
            require(t[key] == sum(c[key] for c in calls) > 0, "wire accounting mismatch: "+key)
        for call, (turn, req) in zip(calls, reqs, strict=True):
            queries = {q["id"] for q in req["queries"]}
            require(req["sha256"] == digest_source and req["span"] == [0, stop]
                    and call["request_sha256"] == digest(req) and call["request_bytes"] == len(wire(req))
                    and call["eligible"] == eligible and call["grid"] == req["budget"]["broad"]
                    and call["turn"] == turn, "request trace mismatch")
            require(set(call["selected"]) == queries == set(call["base"]), "missing query")
            for q in queries:
                picks = call["selected"][q]
                require(len(set(picks)) == len(picks) == req["budget"]["per_query"]
                        and all(type(i) is int and 0 <= i < eligible for i in picks),
                        "invalid candidates")
                if arm != "fusion":
                    require(picks == call["base"][q], "unexpected selection change")
        require(delta["address"] == 0 and delta["pairs"] == pairs, "changed support")
        require(delta["rank_low"] == delta["base"] == 0 and delta["max_abs_cosine_delta"] <= 1e-5,
                f"inspect score/rank drift: {case}/{arm}")
        if arm != "independent":
            expect = [c["field_sha256"] for c in arms["grouped"]["calls"]]
            require(delta["grouped_field_identical"] ==
                    ([c["field_sha256"] for c in calls] == expect), "field summary mismatch")
        print(f"{case:8s} {arm:12s} {t['wall_s']:6.2f} {t['cpu_s']:6.2f} {t['rss_kib']/1024:6.0f}"
              f" {loads:4d} {encodes:4d} {expected_hits:4d} {t['reply_bytes']:6d}"
              f" {delta['max_abs_cosine_delta']:.2g} {str(delta['grouped_field_identical']):>5s}")
    if case == "apollo":
        from apollo import BRACKETS
        calls = arms["fusion"]["calls"]
        for key in ("base", "selected"):
            counts = {}
            for call in calls:
                for q, picks in call[key].items():
                    a, b, _ = BRACKETS[q]
                    counts[q] = sum(a <= i < b for i in picks)
            print("Apollo", key, counts, "brackets", sum(n > 0 for n in counts.values()),
                  "inside", sum(counts.values()))
    return data


if __name__ == "__main__":
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "raw"
    paths = sorted(directory.glob("*.json"))
    require(paths, "no runs")
    print("case     arm          wall_s  cpu_s    MiB load  enc hits  reply max|Δ| field")
    seen = [verify(p)["case"] for p in paths]
    if len(sys.argv) == 1:
        require(set(seen) == set(CASES), "incomplete frozen matrix")
        extra = json.loads((directory.parent / "overlap.json").read_text())
        require(extra["source"] == SOURCES["bbb"][0], "wrong overlap source")
        addresses = set()
        for n, c in zip((16, 17, 32, 16), extra["calls"], strict=True):
            points = set(map(tuple, c["support"]))
            hits = len(points & addresses)
            require(n == c["grid"] == len(points)
                    and hits == c["prior_intersection"] == c["stats"]["feature_hits"]
                    and n-hits == c["stats"]["image_encodings"] == c["stats"]["decoded_frames"],
                    "overlap accounting mismatch")
            addresses.update(points)
            require(c["unique_so_far"] == len(addresses), "wrong address union")
            print(f"overlap n={n} hits={hits} new={n-hits} unique={len(addresses)}")
