"""Linux serial QCSF-2 comparison, one fresh worker per arm/cell; no network."""
import argparse
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "aks-l-qcsf"))
from aks_l import digest, require, wire

ARMS = ("independent", "grouped", "resident", "fusion")
# seconds are labels, not clocks. Only use the locked native video ticks.
SOURCES = {
    "bbb": ("f78f39603e6774907f2faafabf26a667f4a6fc31769ec304a8a8f7c62d280508", 24, 14315),
    "short": ("f7736ccb5d5175b935fbb8c21f2050af00a9d2929795557e9b7771d274434544", 24, 2880),
    "apollo": ("196cb0e89b3b3cf5aef62bbb16601fd1e2967cc3231a6b874d01c7f4754827cf", 2997, 360100),
}
PROMPTS = {
    "bunny": "a large white rabbit in a meadow", "bird": "a bird flying in the sky",
    "tree": "a tall tree standing in the forest", "rodent": "a small squirrel with a nut",
    "butterfly": "a butterfly in flight", "ladder": "an astronaut descending a ladder on the moon",
    "helmet": "a close-up of an astronaut's helmet",
    "flag": "an astronaut raising the American flag on the moon",
    "wide": "a wide shot of astronauts standing on the lunar surface",
}
PAIR = (("bunny", "bird"), ("tree", "rodent"))
# Separate duration, density, grouping, the cost of one extra round, and partial overlap.
CASES = {
    "short": ("short", (16, 16), PAIR),
    "long": ("bbb", (16, 16), PAIR),
    "dense": ("bbb", (64, 64), PAIR),
    "single": ("bbb", (16, 16), (("bunny",), ("tree",))),
    "expand": ("bbb", (16, 16, 32), PAIR + (("bunny", "butterfly"),)),
    "apollo": ("apollo", (24, 24), (("ladder", "helmet"), ("wide", "flag"))),
}
ENV = dict(OMP_NUM_THREADS="2", MKL_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1",
           TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
           PYTHONDONTWRITEBYTECODE="1")
CAP = dict(batch=8, feature_bytes=16 << 20, rgb_bytes=0, text_bytes=1 << 20, clock_bytes=8 << 20)


def plan(case, arm):
    src, counts, groups = CASES[case]
    sha, hz, stop = SOURCES[src]
    for turn, (n, group) in enumerate(zip(counts, groups, strict=True), 1):
        for ids in ([(q,) for q in group] if arm == "independent" else [group]):
            qs = [dict(id=q, text=PROMPTS[q], object=q, hypothesis=q) for q in ids]
            yield turn, dict(sha256=sha, stream=0, time_base=[1, hz], span=[0, stop],
                             queries=qs, low_below=0.2,
                             budget=dict(broad=n, local=0, radius_pts=2*hz, per_query=3,
                                         pairs=n*len(ids)))


def read_cpu():
    return sum(r.ru_utime + r.ru_stime for r in
               (resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)))


def run(weights, video, case, arm):
    from reuse import Session
    calls, audit = [], {}
    requests = list(plan(case, arm))
    cpu, t = read_cpu(), perf_counter()
    session = None
    try:
        for turn, req in requests:
            start = perf_counter()
            if session is None:
                session = Session(weights, **CAP)
            event = arm == "fusion"
            result, field, stats, vectors = session.locate(video, req, return_vectors=event)
            event_start = perf_counter()
            envelope = result
            if event:
                from events import nominate
                picks = nominate(field, vectors, k=3, mode="fusion")
                envelope = dict(result, candidates=[dict(c, query=q) for q, cs in picks.items() for c in cs],
                                selection="fusion")
            stats["nominate_s"] = perf_counter()-event_start if event else 0.
            request_bytes, reply_bytes = len(wire(req)), len(wire(envelope))
            if arm in ("independent", "grouped"):
                session.close()
                session = None
            elapsed = perf_counter()-start
            rows = field["samples"]
            coverage = result["coverage"]
            n = req["budget"]["broad"]
            require(result["proposal_only"] and result["unresolved_alternatives"]
                    and result["source"] == req["sha256"] and result["stream"] == req["stream"]
                    and result["time_base"] == req["time_base"] and result["span"] == req["span"]
                    and result["request_sha256"] == digest(req) and result["field_sha256"] == digest(field)
                    and coverage["between_pts"] == "unknown" and coverage["broad"] == len(rows) == n
                    and coverage["unknown_frames"] == coverage["eligible_frames"]-n,
                    "support or source mismatch")
            support = {r["ordinal"]: r["pts"] for r in rows}
            base, selected = {}, {}
            for q in (item["id"] for item in req["queries"]):
                base[q] = [c["ordinal"] for c in result["candidates"] if c["query"] == q]
                selected[q] = [c["ordinal"] for c in envelope["candidates"] if c["query"] == q]
                require(len(set(selected[q])) == len(selected[q]) == 3, "nomination budget")
                audit[f"{turn}/{q}"] = {
                    "address": digest([list(support.items()), field["unknown_display_runs"]]),
                    "rank_low": digest([[r["matches"][q][k] for k in ("rank", "low")] for r in rows]),
                    "base": base[q], "cos": [r["matches"][q]["cosine"] for r in rows],
                }
            for c in envelope["candidates"]:
                require(c["query"] in selected and support[c["ordinal"]] == c["pts"], "off-grid nomination")
            calls.append(dict(turn=turn, grid=n, request_sha256=digest(req), field_sha256=digest(field),
                              request_bytes=request_bytes, reply_bytes=reply_bytes, field_bytes=len(wire(field)),
                              eligible=coverage["eligible_frames"], selected=selected, base=base,
                              elapsed_s=elapsed, stats=stats))
            del vectors, field, rows
    finally:
        if session is not None:
            session.close()
    total = dict(wall_s=perf_counter()-t, cpu_s=read_cpu()-cpu,
                 rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                 child_max_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    for key in ("model_loads", "probes", "image_encodings", "image_batches", "decoded_frames",
                "text_encodings", "feature_hits", "feature_misses", "text_hits", "clock_hits",
                "feature_evictions", "model_s", "probe_s", "hash_s", "read_s", "preprocess_s",
                "vision_s", "cosine_s", "text_s", "nominate_s"):
        total[key] = sum(c["stats"][key] for c in calls)
    for key in ("request_bytes", "reply_bytes", "field_bytes"):
        total[key] = sum(c[key] for c in calls)
    total["hit_rate"] = total["feature_hits"] / (total["feature_hits"] + total["feature_misses"])
    total["probe_frame_records"] = sum(c["eligible"] * c["stats"]["probes"] for c in calls)
    total["feature_peak_at_return"] = max(c["stats"]["feature_bytes"] for c in calls)
    return dict(case=case, arm=arm, total=total, calls=calls, audit=audit, scorer=result["scorer"])


def compare(ref, row):
    x, y = ref["audit"], row["audit"]
    require(x.keys() == y.keys(), "different query sets")
    checks = {k: sum(x[q][k] != y[q][k] for q in x) for k in ("address", "rank_low", "base")}
    checks["max_abs_cosine_delta"] = max(abs(i-j) for q in x
                                        for i, j in zip(x[q]["cos"], y[q]["cos"], strict=True))
    checks["pairs"] = sum(len(x[q]["cos"]) for q in x)
    checks["grouped_field_identical"] = (
        [c["field_sha256"] for c in row["calls"]] == [c["field_sha256"] for c in ref["calls"]]
        if row["arm"] != "independent" else None)
    return checks


def driver(args):
    args.out.mkdir(parents=True, exist_ok=True)
    meta = dict(env=ENV, cpu_ids=sorted(os.sched_getaffinity(0)), system=platform.system(),
                machine=platform.machine(), python=platform.python_version(), cap=CAP,
                cpu_model=next((line.split(":")[-1].strip() for line in Path("/proc/cpuinfo").read_text()
                                .splitlines() if line.startswith("model name")), "unknown"),
                cpu_max=Path("/sys/fs/cgroup/cpu.max").read_text().strip()
                if Path("/sys/fs/cgroup/cpu.max").exists() else None,
                ffprobe=subprocess.check_output(["ffprobe", "-version"], text=True).splitlines()[0])
    held = {}
    tasks = []
    for i, case in enumerate(args.cases):
        media = getattr(args, CASES[case][0])
        require(media and media.is_file(), "missing source: "+CASES[case][0])
        for rep in range(args.repeat):
            order = ARMS[::-1] if (i+rep) % 2 else ARMS
            tasks.extend((case, rep, arm, media) for arm in order)
    if args.defer_fusion:
        tasks.sort(key=lambda task: task[2] == "fusion")
    for case, rep, arm, media in tasks:
        rows = held.setdefault((case, rep), {})
        t = perf_counter()
        raw = subprocess.check_output([sys.executable, __file__, "--worker", case, arm,
                                       str(args.weights), str(media)], env={**os.environ, **ENV})
        elapsed = perf_counter()-t
        row = rows[arm] = json.loads(raw)
        row["process_s"] = elapsed
        print(case, rep+1, arm, f"{elapsed:.3f}s process", row["total"], flush=True)
        if len(rows) < len(ARMS):
            continue
        order = list(rows)
        for row in rows.values():
            row["vs_grouped"] = compare(rows["grouped"], row)
        for row in rows.values():
            row["audit_sha256"] = digest(row.pop("audit"))
        out = dict(meta=meta, case=case, order=order, repeat=rep+1, arms=rows)
        dest = args.out / f"{case}-{rep+1}.json"
        dest.write_text(json.dumps(out, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        case, arm, weights, video = sys.argv[2:]
        print(wire(run(weights, video, case, arm)).decode())
    else:
        p = argparse.ArgumentParser(description=__doc__)
        p.add_argument("--weights", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        for name in SOURCES:
            p.add_argument("--"+name, type=Path)
        p.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
        p.add_argument("--repeat", type=int, default=1)
        p.add_argument("--defer-fusion", action="store_true")
        driver(p.parse_args())
