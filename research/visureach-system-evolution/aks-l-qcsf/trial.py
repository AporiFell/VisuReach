"""One process per arm. Scores precede label evaluation. Run in a fresh private scratch."""
import json
from pathlib import Path
import resource
import sys
import time

from aks_l import disclose, locate, require, wire
from aks_clip import Clip
from fixture import QUERIES, SHOTS
from selector import select

ARMS = {"serial": (128, 0), "shared": (128, 0), "mixed": (96, 32), "dense": (256, 0)}


class Serial(Clip):
    """Matched batch and model, but no sharing of images between questions."""
    def scores(self, indices):
        all_text, columns = self.text, []
        try:
            for text in all_text:
                self.text = text[None, :]
                columns.append([s[0] for s in super().scores(indices)])
        finally:
            self.text = all_text
        return list(map(list, zip(*columns)))


def hits(chosen):
    counts = {}
    for k, q in enumerate(QUERIES):
        events = [(a, b) for a, b, name in SHOTS if name == q["id"]]
        if not events:  # tea is an unsupported alternative, not a localization positive
            continue
        counts[q["id"]] = [int(any(a <= i < b for i in chosen[k])) for a, b in events]
    return dict(event_bits=counts, events_hit=sum(map(sum, counts.values())))


def run(root, weights, work, arm, out):
    out.mkdir()
    broad, local = ARMS[arm]
    ref = json.loads((work / "reference.json").read_text())
    req = dict(sha256=ref["source_sha256"], time_base=[1, 1000], stream=0, span=[0, 128000],
               queries=QUERIES, low_below=0.2, budget=dict(broad=broad, local=local, radius_pts=2000,
                                                         per_query=3, pairs=4*(broad+local)))
    (out / "request.json").write_bytes(wire(req))
    start, cpu = time.perf_counter(), time.process_time()
    plugin = (Serial if arm == "serial" else Clip)(work / "probe.mp4", req, weights)
    ready = time.perf_counter()
    result, field = locate(req, plugin)
    envelope = wire(result)
    end = time.perf_counter()
    metrics = dict(wall_s=end-start, init_s=ready-start, search_s=end-ready, cpu_s=time.process_time()-cpu,
                   process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, **plugin.stats)
    (out / "proposal.json").write_bytes(envelope)
    (out / "field.json").write_bytes(wire(field))
    (out / "sample_page.json").write_bytes(wire(disclose(result, field)))
    samples = field["samples"]
    chosen = [[c["ordinal"] for c in result["candidates"] if c["query"] == q["id"]] for q in QUERIES]
    frames = [[s["ordinal"] for s in samples] for q in QUERIES]
    scores = [[s["matches"][q["id"]]["cosine"] for s in samples] for q in QUERIES]
    orders = [[i for _, i in sorted(zip(values, f), key=lambda pair: (-pair[0], pair[1]))]
              for values, f in zip(scores, frames)]
    for k, x in enumerate((scores, frames)):
        (out / ("scores.json", "frames.json")[k]).write_bytes(wire(x))
    # Coverage vs ranking: a bracket may be sampled but lose every proposal slot.
    best_event_rank = [min((s["matches"][k]["rank"] for s in samples if a <= s["ordinal"] < b),
                           default=None) for a, b, k in SHOTS]
    row = dict(arm=arm, metrics=metrics, best_event_rank=best_event_rank,
               coverage=result["coverage"], proposal_bytes=len(envelope),
               private_field_bytes=len(wire(field)), field_sha256=result["field_sha256"],
               qcsf_3=hits(chosen), raw_top_3=hits([o[:3] for o in orders]),
               top_1=hits([o[:1] for o in orders]), selected=chosen,
               low_counts={k: v["low_samples"] for k, v in field["distributions"].items()})
    if arm in ("shared", "serial"):
        base = work / "ref/results/longvideobench/clip"
        require(frames == json.loads((base / "frames.json").read_text()), "support differs")
        raw = json.loads((base / "scores.json").read_text())
        chosen0 = json.loads((work / "ref/selection.json").read_text())
        selected, _ = select(root, out / "scores.json", out / "frames.json")
        row.update(max_abs_cosine_delta_vs_reference=max(abs(a-b) for x, y in zip(raw, scores)
                                                         for a, b in zip(x, y)),
                   unchanged_aks_64_hits=hits(chosen0),
                   unchanged_aks_64_overlap=[len(set(a) & set(b)) for a, b in zip(chosen0, selected)])
    (out / "result.json").write_text(json.dumps(row, indent=2) + "\n")
    return row


if __name__ == "__main__":
    aks, model, scratch, arm, output = sys.argv[1:]
    print(json.dumps(run(Path(aks), Path(model), Path(scratch), arm, Path(output))))
