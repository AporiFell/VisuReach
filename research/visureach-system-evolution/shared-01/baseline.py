"""A only: keep a private, disposable handle on the full run's published outputs."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from adaptive import seal
from closure import digest, project
from planner import require

HERE = Path(__file__).resolve().parent


class Full:
    """A fresh URO-06 A request precedes the replay. No saved caller-supplied state."""
    def __init__(self, host):
        require(host.grant.source=="70eceac669f198c10a4b7da216ed2fdb58c0bfe5a39a2a7bd56207e91b5d3fc6",
                "A only admitted for #298")
        result = host.work/"receipt.jsonl"
        stop = threading.Event()
        with tempfile.TemporaryDirectory(dir=host.work) as scratch:
            root = Path(scratch)
            # The private supervisor cleans its work tree on exit. Retain the
            # published files by inode in this same task, never copy pixel data.
            def capture():
                while not stop.wait(.25):
                    for name in ("measurements.json.gz","scan.json","routes.json"):
                        target = host.work/name
                        if not target.exists():
                            for path in root.glob("*/q6-ew-*/c2/"+name):
                                try:
                                    os.link(path,target)
                                except FileNotFoundError:
                                    pass

            watcher = threading.Thread(target=capture)
            watcher.start()
            try:
                subprocess.run(["taskset","-c","0-4",sys.executable,"-B",
                    str(HERE.parent/"uro-10/trials10.py"),str(host.path.parent),
                    "--case","298","--work",str(host.work/"raw"),"--out",str(result),
                    "--seconds","660","--arms","U6-A"],
                    env=dict(os.environ,TMPDIR=scratch,URO4_SPILL_ROOT=scratch),
                    stdout=sys.stderr,check=True)
            finally:
                stop.set()
                watcher.join()
        receipt = json.loads(result.read_bytes())
        require(receipt["status"]=="complete" and receipt["full_verified"] and
                receipt["matches_frozen"] and receipt["source_sha"]==host.grant.source,
                "reject incomplete or different A")
        self.report = {k:receipt[k] for k in ("full_verified","matches_frozen","wall","cpu",
                         "tree_peak","disk_peak_bytes","analysis_ffmpeg_decoded",
                         "original_decoded","independent_verifier_decoded","full_counts")}
        for name in ("measurements.json.gz","routes.json"):
            require(seal(host.work/name)==receipt["seals"]["native"]["c4/"+name]["sha256"],
                    "A payload changed")
        self.scan = json.loads((host.work/"scan.json").read_bytes())
        require(self.scan["frames"] == host.clock and self.scan["raster_count"] == len(host.clock),
                "wrong A clock")
        with gzip.open(host.work/"measurements.json.gz","rb") as f:
            self.doc = json.load(f)
        require(self.doc["source_sha256"]==host.grant.source and
                self.doc["time_base"]==host.meta["time_base"] and
                len(self.doc["comparisons"])==self.report["full_counts"]["relation_roots"],
                "A support differs")

    def query(self, q):
        return project(self.doc,q), dict(projection=True)
