"""Isolated replay of the pinned trigger bridge. No worker, socket or product cache."""
from collections import Counter, OrderedDict
from dataclasses import dataclass
from functools import cache
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from common_lab import (BASE, TREE, WINDOWS, check, digest, json_bytes, read, timed)
import p217_runtime as runtime
import research_bridge as bridge

CP04 = "6466eebe6b618598b6e1a8c33a34f2d33ed62dbe"
SLICE = "4f80e6b4e28e3191c4d13fb7c4f75c7c45c6252d5874e831d570e44665a16639"
MODES = ("base", "project", "pair", "shared", "pressure")


@cache
def projected():
    """Use exactly the audited function, with all callees from the current baseline."""
    src = subprocess.check_output(["git", "-C", BASE, "show",
                                   CP04 + ":video_observer_offline060/python/p217_runtime.py"])
    body = b"".join(src.splitlines(keepends=True)[197:238])
    check(digest(body) == SLICE, "historical projection changed")
    local = {}
    exec(compile(body, "<CP04:198-238>", "exec"), vars(runtime).copy(), local)
    return local["make_candidates"]


@dataclass(frozen=True)
class Scope:
    session: str
    task: str
    grant_epoch: int
    channel: str = "analysis"


class Lru:
    """Bound retained payload. Request-local scratch and Python metadata cost RSS too."""
    def __init__(self, limit):
        self.entries = OrderedDict()
        self.limit = limit
        self.used = self.peak = self.evictions = 0

    def get(self, key):
        if key in self.entries:
            self.entries.move_to_end(key)
            return self.entries[key][0]

    def put(self, key, value, size):
        if size > self.limit:
            return
        if key in self.entries:
            self.used -= self.entries.pop(key)[1]
        while self.used + size > self.limit:
            self.used -= self.entries.popitem(last=False)[1][1]
            self.evictions += 1
        self.entries[key] = (value, size)
        self.used += size
        self.peak = max(self.peak, self.used)


class Session:
    """Single-owner, serial, private snapshot of a newly built synthetic index."""
    def __init__(self, folder, scope, mode):
        check(mode in MODES and scope.channel == "analysis", "invalid research scope")
        self.scope, self.mode = scope, mode
        self.folder = folder
        self.catalog = folder / "catalog.json"
        self.analysis = folder / "analysis"
        self.pairs = Lru(2048 if mode == "pressure" else 128 * 1024)
        self.images = Lru(240000 if mode == "pressure" else 5 * 1024**2)
        self.closed = False
        self.stats = Counter()
        self.project = projected() if mode != "base" else None
        rows = read(self.catalog)
        self.source = Path(rows["source"]["path"])
        self.identity = (scope, TREE, rows["source"]["sha256"], digest(self.catalog.read_bytes()),
                         rows["source"]["time_base"], "v:0/P217/PIL-bilinear/RGB+GRAY")
        self.expected = {row["frame_id"]: digest(self.path(row).read_bytes()) for row in rows["frames"]}

    def path(self, row):
        return self.analysis / f'{row["source_frame"]}.png'

    def close(self):
        self.closed = True
        for store in (self.pairs, self.images):
            store.entries.clear()
            store.used = 0

    def authorize(self, scope):
        if self.closed or scope != self.scope:
            raise PermissionError("inactive or different research scope")

    def validate(self):
        # Identical cost in all replay arms. Do not mask even off-window damage.
        check(digest(self.source.read_bytes()) == self.identity[2], "changed source")
        check(digest(self.catalog.read_bytes()) == self.identity[3], "changed catalogue")
        for row in read(self.catalog)["frames"]:
            check(digest(self.path(row).read_bytes()) == self.expected[row["frame_id"]],
                  "changed analysis raster")

    def run(self, scope, lo, hi):
        self.authorize(scope)
        # JS validates the raw range first. Clamping a valid off-source query may leave lo > hi.
        args = dict(action="triggers", catalog=self.catalog, analysis=self.analysis, start=lo, end=hi)
        try:
            self.validate()
            with patch.object(bridge, "LocalBook", lambda a: Book(a, self)), \
                 patch.object(bridge, "make_candidates",
                              lambda b: self.project(b, (lo, hi)) if self.project
                              else runtime.make_candidates(b)):
                value = bridge.research(args)
            return value
        except BaseException:
            self.close()
            raise


class Book(bridge.LocalBook):
    def __init__(self, args, session):
        super().__init__(args)
        self.session = session

    def key(self, name):
        row = self.by[name]
        return (self.session.identity, name, row["source_frame"], row["pts"],
                row["time_base"], self.height, self.session.expected[name])

    def image(self, name):
        s = self.session
        if name not in self.pixels:
            key = self.key(name)
            value = s.images.get(key)
            if value is None:
                s.stats["png_reads"] += 1
                data = s.path(self.by[name]).read_bytes()
                check(digest(data) == s.expected[name], "changed raster during measurement")
                value = runtime.visual(BytesIO(data), self.height)
                if s.mode in ("shared", "pressure"):
                    for array in value:
                        array.flags.writeable = False
                    s.images.put(key, value, sum(array.nbytes for array in value))
            else:
                s.stats["image_hits"] += 1
            self.pixels[name] = value
        return self.pixels[name]

    def compare(self, left, right):
        s = self.session
        if (left, right) in self.pair_info:
            s.stats["in_request_hits"] += 1
            return self.pair_info[left, right]
        key = self.key(left), self.key(right)
        saved = s.pairs.get(key)
        if saved is not None:
            s.stats["pair_hits"] += 1
            self.pair_info[left, right] = json.loads(saved)
            return self.pair_info[left, right]
        s.stats["comparisons"] += 1
        result = super().compare(left, right)
        if s.mode in ("pair", "shared", "pressure"):
            payload = json_bytes(result)
            s.pairs.put(key, payload, len(payload))
        return result


def replay(folder, mode):
    scope = Scope("synthetic", "overlap", 1)
    projected()
    session = None
    results = []
    for state in ("cold", "warm"):
        def batch():
            nonlocal session
            if session is None:
                session = Session(folder, scope, mode)
            return [json_bytes(session.run(scope, *w)) for w in WINDOWS]

        payloads, timing = timed(batch)
        stores = session.pairs, session.images
        results.append(dict(state=state, **timing, **session.stats,
                            retained=sum(c.used for c in stores),
                            pair_peak=session.pairs.peak, image_peak=session.images.peak,
                            evictions_total=sum(c.evictions for c in stores),
                            lengths=list(map(len, payloads)), hashes=list(map(digest, payloads))))
        session.stats.clear()
    session.close()
    return results


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1]), sys.argv[2])))
