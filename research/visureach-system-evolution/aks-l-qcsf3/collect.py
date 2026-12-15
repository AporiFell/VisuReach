"""Offline CPU collector. Derive portable replay data, not model weights, media or vectors."""
import json
from pathlib import Path
import resource
import sys
from time import perf_counter, process_time

import numpy as np

ROOT = Path(__file__).resolve().parent
Q2 = ROOT.parent / "aks-l-qcsf2"
sys.path[:0] = [str(Q2), str(ROOT.parent / "aks-l-qcsf")]
from aks_l import digest, wire, require, validate
from aks_clip import probe
from events import nominate, _segments, bunny
from events.collect import PHOTO, fixture, apollo
from reuse import Session
from reuse.session import _ClipCPU


def cases():
    for name, broad, local in (("controlled128", 128, 0), ("controlled96+32", 96, 32),
                               ("controlled256", 256, 0), ("apollo124", 124, 0), ("bunny298", 298, 0)):
        if name == "apollo124":
            sha, hz, stop = apollo.SOURCE, 2997, 360100
            labels = [(i, j, q) for q, (i, j, _) in apollo.BRACKETS.items()]
            qs = apollo.QUERIES
        elif name == "bunny298":
            sha, hz, stop = bunny.SOURCE, 24, 14304
            qs, labels = bunny.QUERIES, bunny.LABELS
        else:
            sha, hz, stop = PHOTO, 1000, 128000
            qs, labels = fixture.QUERIES, fixture.SHOTS
        req = dict(sha256=sha, stream=0, time_base=[1, hz], span=[0, stop],
                   low_below=.2, queries=qs, budget=dict(broad=broad, local=local,
                   radius_pts=2*hz, per_query=4, pairs=(broad+local)*len(qs)))
        yield dict(case=name, request=req, labels=labels)


def thumbnail(frames):
    """Fixed 18x32 RGB point lattice, in memory only. No interpolation or CLIP."""
    _, h, w, _ = frames.shape
    y = ((2*np.arange(18)+1)*h)//36
    x = ((2*np.arange(32)+1)*w)//64
    return frames[:, y[:, None], x, :]


class ChangeTap:
    """Only inside a private single-thread worker; observe decoded batches without mutating."""
    def __init__(self):
        self.tiles = {}
        self.wall_s = 0.
        self.cpu_s = 0.

    def __enter__(self):
        original = self.original = _ClipCPU.decode

        def observe(engine, reader, ids, timeline):
            out = original(engine, reader, ids, timeline)
            start, cpu = perf_counter(), process_time()
            self.tiles.update(zip(ids, thumbnail(out), strict=True))
            self.wall_s += perf_counter()-start
            self.cpu_s += process_time()-cpu
            return out

        _ClipCPU.decode = observe
        return self

    def __exit__(self, *args):
        _ClipCPU.decode = self.original

    def changes(self, ids):
        # Missing thumbnail is an error, never treated as zero change.
        if not ids:
            return {}
        frames = np.stack([self.tiles[i] for i in ids]).astype(np.int16)
        delta = np.abs(np.diff(frames, axis=0)).sum((1, 2, 3))
        return dict(zip(ids[1:], map(int, delta), strict=True))


def cpu():
    return sum(r.ru_utime+r.ru_stime for r in (resource.getrusage(resource.RUSAGE_SELF),
                                               resource.getrusage(resource.RUSAGE_CHILDREN)))


def clock():
    return (perf_counter(), cpu())


def elapsed(t):
    return dict(wall_s=perf_counter()-t[0], cpu_s=cpu()-t[1])


def memory():
    return dict(self_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def record(case, video, weights):
    req = case["request"]
    validate(req)
    # A reference time table for scoring only; excluded from measured locator requests.
    pts = probe(video, req).pts
    start = clock()
    with Session(weights) as session, ChangeTap() as tap:
        r, field, cost, vectors = session.locate(video, req, return_vectors=True)
    start_b = clock()
    seg, _, _ = _segments(field, vectors, None, "fusion")
    both = {str(k): nominate(field, vectors, k, "fusion") for k in (3, 4)}
    b_cost = elapsed(start_b)
    start_c = clock()
    ids = [s["ordinal"] for s in field["samples"]]
    require(set(tap.tiles) == set(ids), "expected exactly the same observed support")
    delta = tap.changes(ids)
    c_cost = elapsed(start_c)
    info = dict(collect=elapsed(start), memory=memory(), locator=cost, B_both_and_segment=b_cost,
                C_thumbnail=dict(wall_s=tap.wall_s, cpu_s=tap.cpu_s), C_difference=c_cost)
    require(r["field_sha256"] == digest(field) and r["request_sha256"] == digest(req)
            and r["scorer"]["source_binding"] and r["source"] == req["sha256"]
            and r["stream"] == req["stream"] and r["time_base"] == req["time_base"]
            and all(pts[x["ordinal"]] == x["pts"] for x in field["samples"]), "binding")
    # Ordered support rows contain the exact unrounded, query-specific field readouts.
    keys = [x["id"] for x in req["queries"]]
    rows = [[i, s["pts"], int(g), delta.get(i), [s["matches"][q]["cosine"] for q in keys]]
            for i, g, s in zip(ids, seg, field["samples"], strict=True)]
    targets = [[q, a, b, pts[a], pts[b-1]] for a, b, q in case["labels"]]
    return dict(case=case["case"], request=req, labels=targets, result=r, fusion=both,
                measured=rows, support_sha256=digest(ids),
                unknown_sha256=digest(field["unknown_display_runs"]), cost=info)


def main(argv):
    # A single fresh session per support. No retained vectors; profile.py separately
    # compares full requests across distinct process runs.
    dest, weights, photo, moon, movie = map(Path, argv[:5])
    files = {PHOTO: photo, apollo.SOURCE: moon, bunny.SOURCE: movie}
    jobs = list(cases())
    if len(argv) == 7:
        extra = json.loads(Path(argv[5]).read_text())
        jobs = [extra]
        files = {extra["request"]["sha256"]: Path(argv[6])}
    elif len(argv) != 5:
        raise SystemExit("DEST WEIGHTS PHOTO APOLLO BBB [EXTRA.json EXTRA_VIDEO]")
    dest.mkdir(exist_ok=True)
    for job in jobs:
        row = record(job, files[job["request"]["sha256"]], weights)
        (dest / (job["case"] + ".json")).write_bytes(wire(row) + b"\n")
        print(job["case"], len(row["measured"]), row["cost"]["collect"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
