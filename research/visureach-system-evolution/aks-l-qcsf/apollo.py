"""Additional real moving footage, manually frozen broad ranges, no QA or causal labels."""
import json
from pathlib import Path
import resource
import sys
import time

from aks_l import locate, require, wire
from aks_clip import Clip, sha
from selector import clip_reference

URL = "https://svs.gsfc.nasa.gov/vis/a010000/a010400/a010451/Apollo_11_2_minute_montage_iPod.m4v"
SOURCE = "196cb0e89b3b3cf5aef62bbb16601fd1e2967cc3231a6b874d01c7f4754827cf"
# Fixed before scoring, from independent contact sheet at display ordinals 0,90,...,3600.
# Conservative interior brackets; omissions outside the brackets are not negative labels.
BRACKETS = {
    "ladder": (990, 1711, "an astronaut descending a ladder on the moon"),
    "helmet": (1890, 2611, "a close-up of an astronaut's helmet"),
    "wide": (2790, 3511, "a wide shot of astronauts standing on the lunar surface"),
    "flag": (3240, 3511, "an astronaut raising the American flag on the moon")
}
QUERIES = [dict(id=k, object="astronaut" if k != "flag" else "flag", hypothesis=k, text=v[2])
           for k, v in BRACKETS.items()]


def evaluate(scores, frames, selected=None):
    rows = {}
    for name, s, f in zip(BRACKETS, scores, frames, strict=True):
        a, b, _ = BRACKETS[name]
        rank = [i for _, i in sorted(zip(s, f, strict=True), key=lambda pair: (-pair[0], pair[1]))]
        top = selected[name] if selected else rank[:3]
        rows[name] = dict(top1=rank[0], rank_in_bracket=next(
            (r+1 for r, i in enumerate(rank) if a <= i < b), None), picks=top,
            top1_in_bracket=a <= rank[0] < b, any_pick_in_bracket=any(a <= i < b for i in top))
    return rows


def run(aks, weights, video, work):
    require(sha(video) == SOURCE, "wrong movie")
    work.mkdir()
    stats = dict(source=SOURCE, original=clip_reference(aks, weights, video, QUERIES, work / "ref",
                                                       duration=360100/2997))
    refs = work / "ref/results/longvideobench/clip"
    ref_s, ref_f = [json.loads((refs / (k + ".json")).read_text()) for k in ("scores", "frames")]
    ref_picks = json.loads((work / "ref/selection.json").read_text())
    stats["reference_raw_top3"] = evaluate(ref_s, ref_f)
    stats["reference_selected64_in_bracket"] = {k: sum(v[0] <= x < v[1] for x in selected)
        for (k, v), selected in zip(BRACKETS.items(), ref_picks, strict=True)}
    stats["reference_count_per_query"] = len(ref_f[0])
    stats["reference_last_ordinal"] = ref_f[0][-1]
    n = len(ref_f[0])
    req = dict(sha256=SOURCE, time_base=[1, 2997], stream=0, span=[0, 360100], low_below=0.2,
               queries=QUERIES, budget=dict(broad=n, local=0, radius_pts=5994, per_query=3, pairs=4*n))
    (work / "request.json").write_bytes(wire(req))
    t, c = time.perf_counter(), time.process_time()
    plug = Clip(video, req, weights)
    r, f = locate(req, plug)
    stats["qcsf"] = dict(wall_s=time.perf_counter()-t, cpu_s=time.process_time()-c,
                         process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                         proposal_bytes=len(wire(r)), field_bytes=len(wire(f)), **plug.stats)
    fs = [[s["ordinal"] for s in f["samples"]] for k in BRACKETS]
    ss = [[s["matches"][k]["cosine"] for s in f["samples"]] for k in BRACKETS]
    picks = {k: [c["ordinal"] for c in r["candidates"] if c["query"] == k] for k in BRACKETS}
    stats["qcsf"].update(measured=evaluate(ss, fs, picks), raw_top3=evaluate(ss, fs), support=r["coverage"],
                         last_ordinal=fs[0][-1], common_points=len(set(fs[0]) & set(ref_f[0])))
    (work / "proposal.json").write_bytes(wire(r))
    (work / "field.json").write_bytes(wire(f))
    (work / "result.json").write_text(json.dumps(stats, indent=2) + "\n")
    return stats


if __name__ == "__main__":
    print(run(*map(Path, sys.argv[1:])))
