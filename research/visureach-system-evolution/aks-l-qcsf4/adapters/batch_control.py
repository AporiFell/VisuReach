"""One task = one granted Q3 source/support and its original four co-measured questions.

From aks-l-qcsf4: python -B -m adapters.batch_control /path/to/AKS > /tmp/batch.json
This benchmark is not a policy. Callers cannot batch across tasks or infer permissions.
"""
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time

from adapters import FIELDS, RAW, PROJECTIONS, q3, selector


def request(case, root, batched):
    # The only input is a bundled, pinned research snapshot. Selectors receive no labels.
    data = json.loads((RAW / (case + ".json")).read_bytes())
    record = {k: data[k] for k in FIELDS}
    del data
    pin = q3.digest(record)
    q3.check(pin in PROJECTIONS, "wrong research input")
    qs = [q["id"] for q in record["request"]["queries"]]
    q3.check(len(set(qs)) == len(qs) == 4, "requires four distinct questions")
    inputs = []
    for qi in qs:
        panel = q3.authorize_record(record, qi, 4)
        inputs.append(([x.cosine for x in panel.support], [x.ordinal for x in panel.support]))
    q3.check(all(i == inputs[0][1] for _, i in inputs), "support mismatch")
    by_address = {i: p for i, p, *_ in record["measured"]}
    groups = [inputs] if batched else [[v] for v in inputs]
    cli_s = 0
    wire_bytes = 0
    out = []
    for group in groups:
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "scores.json", Path(tmp) / "frames.json"
            scores, frames = zip(*group)
            wire_bytes += a.write_bytes(q3.encode(scores)) + b.write_bytes(q3.encode(frames))
            rows, stats = selector.select(root, a, b, count=4, model="clip", depth=2)
            cli_s += stats["wall_s"]
            q3.check(len(rows) == len(group), "lost query")
            for ids in rows:
                q3.check(len(set(ids)) == len(ids) == 4 and
                         all(type(i) is int and i in by_address for i in ids), "invalid row")
                out.append(dict(query=qs[len(out)], order=[[i, by_address[i]] for i in ids]))
    return dict(projection_sha256=pin, rows=out, proposal_only=True), dict(
        calls=len(groups), cli_s=round(cli_s, 6), selector_input_bytes=wire_bytes,
        worker_hwm_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        child_hwm_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def cpu():
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    return u.ru_utime + u.ru_stime


def one(case, root, batch):
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    cmd = [sys.executable, "-B", "-m", "adapters.batch_control", str(root), case, str(int(batch))]
    c, t = cpu(), time.perf_counter()
    payload = subprocess.check_output(cmd, env=env, timeout=120)
    result, metrics = json.loads(payload)
    wall = time.perf_counter()-t
    metrics.update(wall_s=round(wall, 6), cpu_s=round(cpu()-c, 6))
    return result, metrics


def summarize(pairs):
    out = {}
    for name in ("separate", "batch"):
        samples = [x[name] for x in pairs]
        out[name] = {k: statistics.median(r[k] for r in samples) for k in samples[0]}
    out["batch_faster"] = sum(x["batch"]["wall_s"] < x["separate"]["wall_s"] for x in pairs)
    out["median_paired_saving_s"] = round(statistics.median(
        x["separate"]["wall_s"]-x["batch"]["wall_s"] for x in pairs), 6)
    return out


def study(root):
    import numpy
    cases = sorted(f.stem for f in RAW.glob("*.json"))
    q3.check(len(cases) == 6, "need original six snapshots")
    pairs = []
    pinned = {}
    for rep in range(2):
        for i, case in enumerate(cases):
            order = ["separate", "batch"][::1 if (i+rep)%2 == 0 else -1]
            entry = dict(case=case, repeat=rep, order=order)
            for name in order:
                result, entry[name] = one(case, root, name == "batch")
                pin = q3.digest(result)
                q3.check(pinned.setdefault(case, pin) == pin, "output changed")
            entry["output_sha256"] = pin
            q3.check(entry["separate"]["selector_input_bytes"] -
                     entry["batch"]["selector_input_bytes"] == 6, "wire accounting changed")
            pairs.append(entry)
    return dict(pin=selector.PIN, python=sys.version.split()[0], numpy=numpy.__version__,
                threads=1, summary=summarize(pairs), pairs=pairs)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(study(Path(sys.argv[1]).resolve()), indent=2))
    elif len(sys.argv) == 4:
        _, path, case, flag = sys.argv
        q3.check(case in {f.stem for f in RAW.glob("*.json")} and flag in ("0", "1"), "bad control")
        print(json.dumps(request(case, path, flag == "1")))
    else:
        raise SystemExit("python -B -m adapters.batch_control /path/to/AKS")
