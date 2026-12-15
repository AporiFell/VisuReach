"""Separate Linux process per condition. Two calls, second with a reworded query."""
import copy
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter

from collect import (Session, ChangeTap, _segments, nominate, probe, _ClipCPU, cases,
                     wire, digest, require, clock, elapsed, memory)
from aks_l import broad
from aks_clip import sha
from scope import pool_for, propose, select

ENV = {"OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "2",
       "TOKENIZERS_PARALLELISM": "false", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
       "PYTHONDONTWRITEBYTECODE": "1"}


def as_record(req, result, field, vectors, delta):
    """Same representation used by offline replay; no oracle labels available."""
    start = clock()
    fused = nominate(field, vectors, 3, "fusion")
    # QCSF-2 emits group spans only on picks. Recompute the segmentation on all
    # same-support vectors to allow later algorithms to address unselected points.
    groups, _, _ = _segments(field, vectors, None, "fusion")
    bcost = elapsed(start)
    keys = [q["id"] for q in req["queries"]]
    rows = [[s["ordinal"], s["pts"], int(g), delta.get(s["ordinal"]),
             [s["matches"][q]["cosine"] for q in keys]]
            for s, g in zip(field["samples"], groups, strict=True)]
    return dict(request=req, result=result, measured=rows, fusion={"3": fused},
                support_sha256=digest([r[0] for r in rows])), bcost


def joint(receipt, roles):
    panels, picks = {}, {}
    for item in receipt["request"]["queries"]:
        q = item["id"]
        p = pool_for(receipt, q, 3)
        if "C" in roles:
            p = p.add(propose(p, receipt, "C"))
        panels[q] = p
        picks[q] = select(p, "marginal")
    return panels, picks


def standalone_change(tap, video, req):
    """Visual-only baseline: no CLIP. Full first probe + verified decoder, same support."""
    t = probe(video, req)
    lo, hi = req["span"]
    ids = broad(t.pts, [i for i, p in enumerate(t.pts) if lo <= p < hi],
                lo, hi, req["budget"]["broad"])
    import decord
    reader = decord.VideoReader(str(video), ctx=decord.cpu(0), num_threads=1, fault_tol=0)
    require(len(reader) == len(t.pts), "decoder length")
    for n in range(0, len(ids), 8):
        _ClipCPU.decode(None, reader, ids[n:n+8], t)
    require(sha(video) == t.sha256, "changed media")
    return ids, {i: t.pts[i] for i in ids}


def run(roles, weights, video):
    queries = next(c["request"] for c in cases() if c["case"] == "apollo124")
    queries["budget"]["per_query"] = 3
    alternate = copy.deepcopy(queries)
    alternate["queries"][0]["text"] = "an astronaut beside the lunar module ladder"
    start = clock()
    rounds = []
    # Deliberate serial reuse for both calls, trusting a single immutable local snapshot.
    with Session(weights) as session, ChangeTap() if "C" in roles else Null() as tap:
        for n, req in enumerate((queries, alternate)):
            tic = clock()
            k, costs = 3, {}
            qs = [x["id"] for x in req["queries"]]
            if roles == "C":
                if n == 0:
                    ids, pts = standalone_change(tap, video, req)
                else:
                    require(sha(video) == req["sha256"], "changed media")
                stats = dict(decoded_frames=0 if n else len(ids), image_encodings=0,
                             probes=0 if n else 1, model_loads=0, text_encodings=0,
                             feature_hits=0, rgb_lattice_hits=len(ids) if n else 0)
            else:
                r, f, stats, v = session.locate(video, req, return_vectors="B" in roles)
                ids = [s["ordinal"] for s in f["samples"]]
                pts = {s["ordinal"]: s["pts"] for s in f["samples"]}
                require(r["field_sha256"] == digest(f), "unbound field")
            independent = {}
            if "C" in roles:
                tick = clock()
                delta = tap.changes(ids)
                order = sorted(delta, key=lambda i: (-delta[i], i))[:k]
                independent["C"] = dict.fromkeys(qs, order)
                costs["C_deltas_rank"] = elapsed(tick)
            if "A" in roles:
                independent["A"] = {q: [x["ordinal"] for x in r["candidates"] if x["query"] == q]
                                    for q in qs}
            if roles == "B":
                tick = clock()
                out = nominate(f, v, k, "fusion")
                independent["B"] = {q: [x["ordinal"] for x in row] for q, row in out.items()}
                costs["B_rank"] = elapsed(tick)
            if len(roles) == 1:
                picks = independent[roles]
            else:
                tick = clock()
                receipt, costs["B_and_extra_segmentation"] = as_record(req, r, f, v, delta if "C" in roles else {})
                panels, picks = joint(receipt, roles)
                independent["B"] = {q: list(p.votes[1].order) for q, p in panels.items()}
                for q in qs:
                    require(all(list(vote.order) == independent[vote.role][q] for vote in panels[q].votes),
                            "panel changed a provider")
                costs["B_to_combined_inclusive"] = elapsed(tick)
            require(all(len(row) == len(set(row)) == k and set(row) <= set(ids)
                        for row in picks.values()), "unequal cap")
            # Equal compact proposal wire for all arms. Internal scores, gaps, origins kept private.
            packet = dict(source=req["sha256"], stream=req["stream"], time_base=req["time_base"],
                          request=digest(req), support=digest(list(pts.items())),
                          proposal_only=True, unknown_between=True, provider=roles,
                          rows={q: [[i, pts[i], [name for name in roles if i in independent[name][q]]]
                                    for i in row] for q, row in picks.items()})
            size = len(wire(packet))
            rounds.append(dict(total=elapsed(tic), parts=costs, session=stats,
                               sample_count=len(ids), support=packet["support"], request=packet["request"],
                               original=independent, picks=picks, wire_bytes=size))
    result = dict(total=elapsed(start), memory=memory(), rounds=rounds)
    if "C" in roles:
        result["C_tap"] = dict(wall_s=tap.wall_s, cpu_s=tap.cpu_s)
    return result


class Null:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        pass


def measure(weights, video, dest):
    output = {}
    for arm in ("A", "C", "B", "ABC", "AB"):
        start = perf_counter()
        raw = subprocess.check_output([sys.executable, __file__, "--one", arm, weights, video],
                                      env={**os.environ, **ENV})
        result = json.loads(raw)
        result["worker_wall_s"] = perf_counter()-start
        output[arm] = result
        print(arm, result["total"], result["memory"], flush=True)
    for arm in output:
        for n, row in enumerate(output[arm]["rounds"]):
            require(all(row[x] == output["A"]["rounds"][n][x] for x in ("request", "support")), "grid")
            require(all(row["original"][x] == output[x]["rounds"][n]["picks"] for x in arm), "provider")
    meta = dict(env=ENV, os=platform.system(), python=platform.python_version(),
                cpu_model=next((s.split(":")[-1].strip() for s in Path("/proc/cpuinfo").read_text()
                                .splitlines() if s.startswith("model name")), None),
                ffprobe=subprocess.check_output(["ffprobe", "-version"], text=True).splitlines()[0])
    Path(dest).write_text(json.dumps(dict(machine=meta, arms=output), indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    if sys.argv[1] == "--one":
        print(wire(run(sys.argv[2], *map(Path, sys.argv[3:]))).decode())
    else:
        measure(*sys.argv[1:])
