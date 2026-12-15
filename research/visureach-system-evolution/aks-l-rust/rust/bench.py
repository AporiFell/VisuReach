"""Linux only. Execute from this directory with the path to a fresh Rust build."""
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import resource
import subprocess
import sys
from time import perf_counter_ns as now, process_time_ns as cpu

import checks
import reference as py

ARMS = ("inline", "python", "rust")
SIZES = (32, 512, 4096)
BATCHES = (1, 8, 32)
REPEATS = 7


def hwm():
    with open("/proc/self/status") as f:
        return next(int(line.split()[1]) for line in f if line.startswith("VmHWM:"))


def child_cpu():
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round(1e9 * (u.ru_utime + u.ru_stime))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def call(cmd, packet):
    p = subprocess.run(cmd, input=packet, capture_output=True, check=True)
    return p.stdout, p.stderr


def trial(binary, arm, n, k):
    # A new host for every observation: no carry-over of process peaks or children.
    rows, queries = checks.sample(n, k)
    cmd = [binary] if arm == "rust" else [sys.executable, "-B", "reference.py"]
    base = hwm()
    child0, cpu0, t0 = child_cpu(), cpu(), now()
    pack = unpack = parse = emit = peak = 0
    if arm == "inline":
        t = now()
        out = py.solve(rows, queries)
        kernel = now()-t
    else:
        t = now()
        packet = py.encode(rows, queries)
        pack = now()-t
        reply, meta = call(cmd, packet)
        parse, kernel, emit, peak = map(int, meta.split())
        t = now()
        out = list(py.RESULT.iter_unpack(reply))
        unpack = now()-t
    # Materialize request-local provenance; no model, source delivery or verification.
    t = now()
    bound = [(queries[v[0]], rows[v[1]], v[2:]) for v in out]
    join = now()-t
    wall, host_cpu, worker_cpu = now()-t0, cpu()-cpu0, child_cpu()-child0
    host_peak = hwm()
    if arm == "inline":
        packet = py.encode(rows, queries)
        reply = b"".join(py.RESULT.pack(*r) for r in out)
    result = dict(arm=arm, n=n, k=k, host_base_kib=base, host_peak_kib=host_peak,
                  worker_peak_kib=peak, result_count=len(bound), wall=wall, kernel=kernel,
                  host_cpu=host_cpu, worker_cpu=worker_cpu, pack=pack, unpack=unpack,
                  parse=parse, emit=emit, join=join, input_bytes=len(packet),
                  output_bytes=len(reply), input_hash=digest(packet), output_hash=digest(reply))
    if arm != "inline":
        # Controls outside timing. A copy sensitivity probe, not an IPC copy counter.
        a, b = memoryview(packet), memoryview(reply)
        t = now()
        one, two = bytes(a), bytes(b)
        result["copy_probe"] = now()-t
        assert one == packet and two == reply
        t = now()
        echoed, _ = call(cmd + ["echo"], packet)
        result["echo"] = now()-t
        assert echoed == packet
        t = now()
        empty, _ = call(cmd + ["noop"], b"")
        result["noop"] = now()-t
        assert empty == b""
    print(json.dumps(result))


def bench(binary):
    checks.test(binary)
    rng = random.Random(7431)
    host = dict(machine=platform.machine(), kernel=platform.release(),
                python=sys.version, rust=subprocess.check_output(["rustc", "-V"], text=True).strip(),
                cpu_affinity=len(os.sched_getaffinity(0)),
                binary_bytes=Path(binary).stat().st_size,
                sources={s: digest(Path(s).read_bytes()) for s in
                         ("reference.py", "checks.py", "pilot.rs", "bench.py")})
    all_runs = []
    work = [(n,k,i) for i in range(REPEATS) for n in SIZES for k in BATCHES]
    rng.shuffle(work)
    fingerprints = {}
    for n, k, i in work:
        for pos, arm in enumerate(rng.sample(ARMS, len(ARMS))):
            cmd = [sys.executable, "-B", "bench.py", binary, arm, str(n), str(k)]
            v = json.loads(subprocess.check_output(cmd))
            v.update(pair=i, position=pos)
            key = v["input_hash"], v["output_hash"]
            assert fingerprints.setdefault((n,k), key) == key
            all_runs.append(v)
    print(len(all_runs), "runs, exact per-cell input and output agreement", file=sys.stderr)
    print(json.dumps({"host":host,"runs":all_runs}, separators=(",", ":")))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if len(sys.argv) == 2:
        bench(sys.argv[1])
    else:
        trial(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
