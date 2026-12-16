"""Serial integration of the byte lease into real Q6 EW discovery calls."""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
VSE = HERE.parents[1]
sys.path.insert(0, str(VSE/"aks-l-qcsf6"))
sys.path.insert(0, str(HERE.parent))
from artifacts.contract import Scope, Identity, CacheKey, Store
from checkpoint import Checkpoint, stamp, source_digest, require
from measurements import EW, external_lock


def executable():
    path = Path(shutil.which("ffmpeg")).resolve(strict=True)
    return str(path), stamp(path)


class ReuseCheckpoint(Checkpoint):
    """One trusted worker, immutable whole-source grant and serialized provider."""
    def __init__(self, *args, raster_cap, ttl_ns=300_000_000_000, **kwargs):
        super().__init__(*args, **kwargs)
        require(self.grant["scope"] == "whole:stream0:v1" and not self.parallel_safe
                and not self.replacements and self.options["reuse"], "unsupported owner")
        self.raster_bound = Scope(self.grant["task_id"], self.grant["scope"],
                           (self.grant["source"], self.identity, 0))
        self.cancelled = Event()
        self.request = self.ff = None
        self.raster_store = Store(self.raster_bound, raster_cap, self._admit, ttl_ns)
        self.physical = Counter()
        self.by_call = []

    def cancel(self):
        self.cancelled.set()  # cooperative; no borrowed data returned after failed guard

    def _valid(self, req):
        if self.cancelled.is_set() or self.grant != dict(task_id=self.raster_bound.task,
                scope=self.raster_bound.grant, source=self.raster_bound.source[0]):
            self.revoked = True
        ok = super()._valid(req)
        if not ok:
            self.raster_store.close()
        return ok

    def _admit(self):
        return (self.active and self.request is not None and self._valid(self.request)
                and executable() == self.ff)

    def _guard(self, req):
        require(self.active and self._valid(req), "inactive or denied")
        self.physical["extra_hash_reads"] += 1
        self.physical["extra_hash_bytes"] += self.identity[2]
        if source_digest(self.path) != self.raster_bound.source[0]:
            self.revoked = True
        require(self._valid(req), "source or scope denied")
        if self.ff is None:
            self.ff = executable()
            self.version = sha256(subprocess.check_output(["ffmpeg","-version"])).hexdigest()
            meta = json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v",
                "-show_entries","stream=index,codec_name,width,height,time_base,pix_fmt,color_range,"
                "color_space,color_primaries,color_transfer,chroma_location","-of","json",self.path]))
            self.stream, = meta["streams"]
            require(self.stream["index"] == 0, "wrong stream")
        require(executable() == self.ff, "decoder changed")

    def _key(self, binding, rows, fmt):
        info, _ = binding
        require(info["sha256"] == self.grant["source"] and all(info[k]==self.stream[k]
                for k in ("time_base","width","height")), "unbound stream")
        width, height = 320, max(8, round(info["height"]*320/info["width"]))
        shape = (height, width, 3)
        recipe = (EW, "clock.raster_stream", self.ff, self.version,
                  json.dumps(self.stream,sort_keys=True), "noautorotate", "map:0:v:0",
                  "threads:1,filter_threads:1", "select_window" if fmt=="rgb24" else "global",
                  "scale:auto-source-colors", shape, fmt, "passthrough", "uint8")
        support = tuple((r["frame"],r["pts"]) for r in rows)
        identity = Identity(fmt,self.raster_bound.source,support,recipe)
        return CacheKey(identity,"ew/ordered-planes/v1"), shape

    def _dispatch(self, req):
        if req["algorithm"] not in {"dacf","relations","fine"}:
            return super()._dispatch(req)
        with external_lock:
            self.request = req
            try:
                self._guard(req)
                self.measures._bind()
                return self._leased(req)
            except BaseException:
                # A failed dispatch may have produced private native state.
                # Do not reuse the failed call's intermediate on retry.
                if self.measures is not None:
                    self.measures.artifacts.pop(req["call_id"], None)
                    if req["algorithm"]=="relations":
                        self.measures.routes = None
                    if req["algorithm"]=="dacf":
                        self.measures.scan = None
                self.raster_store.invalidate()
                self.physical["aborts"] += 1
                raise
            finally:
                self.request = None

    def _leased(self, req):
        import numpy as np
        import evidenweft_runtime.indexing as ix
        import evidenweft_runtime.relations as rel
        from evidenweft_runtime.demand import support_windows
        stream, probe, demand = ix.raster_stream, rel.probe_source, ix.index_demand_source
        require(stream is rel.raster_stream, "incompatible raster recipes")
        algo, cid = req["algorithm"], req["call_id"]
        pending, binding = [], []
        costs = Counter()

        def observe_probe(path):
            value = probe(path)
            binding.append(value)
            return value

        def borrow(key, shape):
            planes = stack.enter_context(self.raster_store.borrow(self.raster_bound,key,consumer=cid))
            if planes is not None:
                require(len(planes)==len(key.identity.support), "incomplete lease")
                return tuple(np.frombuffer(v,np.uint8).reshape(shape) for v in planes)

        def full_stream(path, size, n):
            require(Path(path)==self.path, "changed source")
            source = self.measures.binding if algo=="dacf" else binding[-1]
            key, shape = self._key(source,source[1],"bgr24")
            require(size==shape[1::-1] and n==len(key.identity.support), "partial raster plan")
            views = borrow(key, shape)
            costs["global_supported"] += n
            if views is not None:
                costs["global_hits"] += n
                yield from views
                return
            outputs = []
            retain = n * shape[0] * shape[1] * 3 <= self.raster_store.capacity
            if not retain:
                costs["oversize"] += 1
            for frame in stream(path, size, n):
                require(frame.shape==shape and frame.dtype=="uint8", "wrong pixel type")
                if retain:
                    outputs.append(frame.tobytes())
                costs["global_emitted"] += 1
                yield frame
            require(costs["global_emitted"]==n,"missing global pixels")
            if retain:
                pending.append((key, tuple(outputs)))

        def local(path, directory, **kw):
            require(path==self.path and not directory.exists() and kw["roi"] is not None
                    and kw["dimensions"]==("D1","D2","D3") and kw["ranking_scope"]=="roi_local"
                    and set(kw)=={"runtime_root","source_binding","dimensions","bounds_pts","roi",
                                  "ranking_scope"}, "unsupported local recipe")
            info, clock = kw["source_binding"]
            windows = support_windows(clock, kw["bounds_pts"])
            groups = {}
            for row in clock:
                w = int(row["seconds"] // 30)
                if w in windows:
                    groups.setdefault(w, []).append(row)
            pool, missing, expected = {}, [], []
            for rows in groups.values():
                key, shape = self._key((info,clock), rows, "rgb24")
                expected.extend(r["pts"] for r in rows)
                views = borrow(key, shape)
                if views is None:
                    missing.append(key)
                else:
                    for r, frame in zip(rows,views,strict=True):
                        pool["rgb24",r["frame"]] = frame
            hits = len(pool)
            result = demand(path,directory,shared_rasters=pool,**kw)
            counts = result["stage_counts"]
            require(result["coverage"]["support_pts"]==expected and len(pool)==len(expected)
                    and counts["raster_emitted_by_decoder"]==len(expected)-hits
                    and counts["dimension_windows_computed"]==3*len(groups)
                    and all(a.shape==shape and a.dtype=="uint8" for a in pool.values()),
                    "incompatible window or incomplete measurement")
            # Copy one missing window at a time, never stage a second copy of
            # an oversize pack. Native EW still holds its own working arrays.
            for key in missing:
                if len(key.identity.support)*shape[0]*shape[1]*3 > self.raster_store.capacity:
                    costs["oversize"] += 1
                else:
                    pending.append((key, pool))
            costs.update(roi_supported=len(expected),roi_hits=hits,roi_emitted=len(expected)-hits,
                         dimension_windows=counts["dimension_windows_computed"])
            return result

        with ExitStack() as stack:
            if algo=="fine":
                stack.enter_context(patch.object(ix,"index_demand_source",local))
            else:
                if algo=="relations":
                    stack.enter_context(patch.object(rel,"probe_source",observe_probe))
                stack.enter_context(patch.object(ix if algo=="dacf" else rel,"raster_stream",full_stream))
            result = super()._dispatch(req)
            self._guard(req)
            for key, data in pending:
                planes = (tuple(data["rgb24",i].tobytes() for i,_ in key.identity.support)
                          if isinstance(data,dict) else data)
                self.raster_store.put(self.raster_bound,key,planes,producer=cid)
            require(self._admit(), "expired handoff")
            self.physical.update(costs)
            if len(self.by_call)<self.raster_store.event_cap and len(cid)<=128:
                self.by_call.append(dict(id=cid,algorithm=algo,retained=self.raster_store.payload,**costs))
            else:
                self.physical["dropped_call_records"] += 1
        return result

    def run(self, *args, **kw):
        try:
            return super().run(*args, **kw)
        finally:
            self.raster_store.close()

    def __exit__(self, *exc):
        try:
            self.raster_store.close()
        finally:
            super().__exit__(*exc)
