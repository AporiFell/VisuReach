"""URO-02: one trusted process, one serialized Q6 conversation. No evidence cache."""
from collections import Counter, OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import shutil
import sys
from threading import Event

HERE = Path(__file__).resolve().parent
VSE = HERE.parents[1]
sys.path.insert(0, str(VSE / "aks-l-qcsf6"))
from checkpoint import Checkpoint, require, source_digest, stamp
from measurements import EW, external_lock


@dataclass(frozen=True)
class Window:
    grant: tuple         # task, source SHA-256, scope (never an authorization token)
    source_stamp: tuple
    stream: int
    time_base: str
    native: tuple
    decoder: tuple
    recipe: tuple
    shape: tuple
    support: tuple      # all (ordinal, integer PTS), in original order

    @property
    def nbytes(self):
        h, w, channels = self.shape
        return len(self.support)*h*w*channels


class TaskStore:
    """Serial owner only. Leases pin whole windows; capacity is retained pixel bytes."""
    def __init__(self, capacity):
        require(type(capacity) is int and capacity >= 0, "invalid payload cap")
        self.capacity = capacity
        self.entries = OrderedDict()
        self.closed = False
        self.payload = 0
        self.pins = Counter()
        self.stats = Counter()
        self.events = []

    @contextmanager
    def borrow(self, keys, call_id):
        import numpy as np
        require(not self.closed, "closed pool")
        pins, views = [], {}
        try:
            for key in keys:
                found = self.entries.get(key)
                if found is None:
                    continue
                producer, planes = found
                self.entries.move_to_end(key)
                self.pins[key] += 1
                pins.append(key)
                for (ordinal, _), raw in zip(key.support, planes, strict=True):
                    views["rgb24", ordinal] = np.frombuffer(raw, np.uint8).reshape(key.shape)
                self.events.append((producer, call_id, len(planes),
                                    sha256(repr(key.support).encode()).hexdigest()))
            yield views
        finally:
            for key in pins:
                self.pins[key] -= 1
                if not self.pins[key]:
                    del self.pins[key]
            views.clear()

    def publish(self, key, views, producer):
        require(not self.closed, "closed pool")
        if key in self.entries:
            return
        if key.nbytes > self.capacity:
            self.stats["oversize"] += 1
            return
        while self.payload + key.nbytes > self.capacity:
            victim = next((k for k in self.entries if k not in self.pins), None)
            if victim is None:
                self.stats["busy_bypass"] += 1
                return
            del self.entries[victim]
            self.payload -= victim.nbytes
            self.stats["evict"] += 1
        planes = tuple(views["rgb24", i].tobytes() for i, _ in key.support)
        require(sum(map(len, planes)) == key.nbytes, "payload shape")
        self.entries[key] = producer, planes
        self.payload += key.nbytes
        self.stats["peak_retained"] = max(self.stats["peak_retained"], self.payload)
        self.stats["publish"] += 1

    def clear(self, *, close=False):
        # Called by the serial owner after all native consumers have unwound.
        require(not self.pins, "outstanding leases")
        self.entries.clear()
        self.payload = 0
        self.closed |= close


def decoder():
    path = Path(shutil.which("ffmpeg")).resolve(strict=True)
    return str(path), stamp(path)


class LeasingCheckpoint(Checkpoint):
    """Private experimental wrapper; no change to Q6 product or pinned EW source."""
    def __init__(self, *args, raster_cap, **kwargs):
        super().__init__(*args, **kwargs)
        require(not self.parallel_safe and not self.replacements and self.options["reuse"],
                "only stock serialized Q6 with reuse")
        self.store = TaskStore(raster_cap)
        self.cancelled = Event()
        self.owner = tuple(self.grant[n] for n in ("task_id","source","scope"))

    def cancel(self):
        # A signal, not mid-FFmpeg preemption. Only the owner mutates the store.
        self.cancelled.set()

    def _valid(self, req):
        if self.cancelled.is_set() or tuple(self.grant.get(n) for n in
                ("task_id","source","scope")) != self.owner:
            self.revoked = True
        ok = super()._valid(req)
        if not ok and not self.store.pins:
            self.store.clear(close=True)
        return ok

    def _guard(self, req):
        require(self.active and self._valid(req), "inactive or denied")
        self.store.stats["source_hash_checks"] += 1
        self.store.stats["source_hash_bytes"] += self.identity[2]
        if source_digest(self.path) != self.owner[1]:
            self.revoked = True
        require(self._valid(req), "changed source or denied")

    def _dispatch(self, req):
        if req["algorithm"] != "fine":
            return super()._dispatch(req)
        with external_lock:
            try:
                self._guard(req)
                self.measures._bind()
                return self._leased_call(req)
            except BaseException:
                if self.measures is not None:
                    self.measures.artifacts.pop(req["call_id"], None)
                self.store.clear(close=self.revoked or self.cancelled.is_set())
                self.store.stats["abort"] += 1
                raise

    def _leased_call(self, req):
        import evidenweft_runtime.indexing as ix
        from evidenweft_runtime.demand import support_windows
        from contextlib import ExitStack
        original = ix.index_demand_source
        staged = []
        cid = req["call_id"]

        def use_windows(path, directory, **kw):
            require(path == self.path and not directory.exists() and kw["roi"] is not None
                    and kw["dimensions"] == ("D1","D2","D3")
                    and kw["ranking_scope"] == "roi_local"
                    and set(kw) == {"runtime_root","source_binding","dimensions",
                                    "bounds_pts","roi","ranking_scope"}, "unknown recipe")
            info, clock = kw["source_binding"]
            require(info["sha256"] == self.owner[1], "source mismatch")
            windows = support_windows(clock, kw["bounds_pts"])
            groups = {}
            for row in clock:
                # Match the pinned EW grouping, not a new rounded clock.
                window = int(row["seconds"] // 30)
                if window in windows:
                    groups.setdefault(window, []).append((row["frame"],row["pts"]))
            native = info["width"], info["height"]
            shape = max(8, round(native[1]*320/native[0])), 320, 3
            ff = decoder()
            keys = [Window(self.owner, self.identity, 0, info["time_base"], native, ff,
                    (EW,"raster_stream","select-window","noautorotate","scale","rgb24"),
                    shape, tuple(support)) for support in groups.values()]
            self._guard(req)
            pool = stack.enter_context(self.store.borrow(keys, cid))
            hits = len(pool)
            missing = [k for k in keys if k not in self.store.entries]
            result = original(path, directory, shared_rasters=pool, **kw)
            expected = [p for k in keys for _,p in k.support]
            counts = result["stage_counts"]
            require(decoder() == ff and result["coverage"]["support_pts"] == expected
                    and len(pool) == len(expected)
                    and counts["raster_emitted_by_decoder"] == len(expected)-hits
                    and counts["dimension_windows_computed"] == 3*len(keys)
                    and all(pool["rgb24",i].shape == shape and pool["rgb24",i].dtype == "uint8"
                            for k in keys for i,_ in k.support), "EW contract changed")
            staged.append((missing, pool, hits))
            return result

        # Measures imports this function inside _fine. Serialize the module binding
        # as Q6 already does for EW; always restore it even on native failure.
        with ExitStack() as stack:
            ix.index_demand_source = use_windows
            try:
                result = super()._dispatch(req)
            finally:
                ix.index_demand_source = original
            self._guard(req)
            for missing, pool, hits in staged:
                for key in missing:
                    self.store.publish(key, pool, cid)
                self.store.stats["hit_rasters"] += hits
            self._guard(req)
            return result

    def run(self, *args, **kw):
        try:
            return super().run(*args, **kw)
        finally:
            self.store.clear(close=True)

    def __exit__(self, *exc):
        try:
            self.store.clear(close=True)
        finally:
            super().__exit__(*exc)
