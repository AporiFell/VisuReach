"""Generate fresh media and time complete paired requests, not planner decisions."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from inputs_q5 import ensure, prepare
from process_meter import launch, wire
from protocol import CASES


HERE = Path(__file__).resolve().parent
WORKER = HERE / "worker.py"


def invoke(entry, path, description, case, reuse, roots):
    return launch(entry, dict(case=case, reuse=reuse, path=str(path),
                              description=description, roots=roots))


def environment():
    packages = {}
    for name in ("numpy", "psutil", "Pillow", "opencv-python-headless", "torch", "transformers", "decord"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pass
    tools = {tool: subprocess.check_output([tool, arg], text=True).splitlines()[0]
             for tool, arg in (("ffmpeg", "-version"), ("ffprobe", "-version"), ("node", "--version"))}
    return dict(platform=platform.system(), machine=platform.machine(), python=platform.python_version(),
                visible_cores=os.cpu_count(), packages=packages, tools=tools, sample_sleep_ms=4)


def run(suite, dest, roots, repeat, only):
    todo = [n for n,c in CASES.items() if c["suite"] == suite and (not only or n in only)]
    ensure(todo and all(k in todo for k in only), "unexpected or empty group")
    records = []
    meta = {}
    target = Path(dest)
    ensure(not target.exists(), "refusing to overwrite a result")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="q5-fixtures-") as scratch:
        for name in dict.fromkeys(CASES[case]["source"] for case in todo):
            path, manifest = prepare(name, Path(scratch)/name)
            meta[name] = manifest
            for index,case in enumerate(todo):
                if CASES[case]["source"] != name:
                    continue
                for rep in range(repeat):
                    pair = []
                    order = [False, True] if (rep + index) % 2 == 0 else [True, False]
                    for reuse in order:
                        row = invoke(WORKER, path, manifest, case, reuse, roots)
                        row.update(rep=rep, position=len(pair))
                        pair.append(row)
                        records.append(row)
                        print(case, "on" if reuse else "off", rep,
                              round(row["cost"]["wall_ns"]/1e6, 1), "ms", flush=True)
                    for field in ("output_sha256", "proposed", "verified", "facts", "calls"):
                        ensure(pair[0][field] == pair[1][field], "arm mismatch: "+case+" "+field)
                    for receipt in pair[0]["facts"]:
                        ensure(receipt["ordinal"] == receipt["pts"] == 0 and
                               receipt["sha256_rgb"] == manifest["first_sha256_rgb"],
                               "original delivery disagrees with independent decoder")
    packet = dict(suite=suite, fixtures=meta, environment=environment(), rows=records,
                  protocol={c: CASES[c] for c in todo})
    with target.open("xb") as out:
        out.write(wire(packet)+b"\n")
    return packet


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=sorted({c["suite"] for c in CASES.values()}))
    p.add_argument("destination")
    p.add_argument("--only", nargs="*", default=[])
    p.add_argument("--repeat", type=int, default=2)
    for name in ("ew_root", "pl_root", "aks_root", "weights"):
        p.add_argument("--"+name.replace("_","-"), type=Path)
    return p


if __name__ == "__main__":
    opts = parser().parse_args()
    roots = {k: str(v.resolve(strict=True)) for k,v in vars(opts).items() if isinstance(v, Path)}
    ensure(opts.repeat >= 1, "repeat must be positive")
    run(opts.suite, opts.destination, roots, opts.repeat, opts.only)
