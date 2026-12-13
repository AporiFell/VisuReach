"""Emit aggregate-only rows after checking the complete response and index per arm."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from common_lab import check, child, digest, fixture, index, read
from overlap import MODES
from pipeline import Pipeline, build, signatures


def emit(**values):
    print(json.dumps(values), flush=True)


def benchmark(root, rounds):
    short = fixture(root / "media")
    long = fixture(root / "media", True)
    emit(short=digest(short.read_bytes()), long=digest(long.read_bytes()))
    folder = root / "index"
    index(short, folder)
    truth = None
    for i in range(rounds):
        for mode in MODES[i % len(MODES):] + MODES[:i % len(MODES)]:
            for row in child("overlap.py", folder, mode):
                hashes = row.pop("hashes")
                truth = truth or hashes
                check(hashes == truth, "changed serialized trigger response")
                emit(group="trigger", trial=i+1, mode=mode, **row)

    variants = ("base", "one", "two", "pressure")
    expected = None
    for i in range(rounds):
        for mode in variants[i % len(variants):] + variants[:i % len(variants)]:
            with TemporaryDirectory(dir=root) as temp:
                out = Path(temp)
                for state in ("cold", "restart"):
                    row = child("pipeline.py", long, out, mode)
                    hashes = signatures(out)
                    expected = expected or hashes
                    check(hashes == expected, "changed index")
                    check(row["reused_manifest"] == (0 if state == "cold" else 3), "incomplete reuse")
                    if mode != "base":
                        check(row["selected"] == (126 if state == "cold" else 0)
                              and row["decoders"] == int(state == "cold"), "duplicate selection")
                    emit(group="index", trial=i+1, mode=mode, state=state, **row)
    cancel_and_recover(root, long, expected)


def cancel_and_recover(root, long, expected):
    def cancel(event, key):
        nonlocal start
        if (event, key) == ("submitted", 1):
            start = perf_counter()
            job.stop.set()

    def fail(event, key):
        if (event, key) == ("finished", 1):
            raise RuntimeError("simulated worker failure")

    for hook, exc in ((cancel, InterruptedError), (fail, RuntimeError)):
        out = root / hook.__name__
        job = Pipeline(hook=hook)
        start = None
        try:
            build(long, out, job)
        except exc:
            drain = round((perf_counter()-start)*1000, 2) if start is not None else None
        else:
            raise AssertionError("expected interruption")
        check(not (out / "manifest.json").exists(), "partial index")
        check(set(out.iterdir()) == {out / "checkpoints"}, "orphan staging files")
        count = int(hook is fail)
        check(job.stats["published"] == list(range(count)), "non-prefix publication")
        retry = Pipeline()
        build(long, out, retry)
        check(signatures(out) == expected and retry.stats["reused"] == count, "recovery mismatch")
        emit(group=hook.__name__, drain_ms=drain, before=job.stats, retry=retry.stats,
             catalog=read(out / "manifest.json")["catalog_frame_count"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    check(args.rounds >= 1, "positive rounds required")
    with TemporaryDirectory() as temp:
        benchmark(Path(temp), args.rounds)
