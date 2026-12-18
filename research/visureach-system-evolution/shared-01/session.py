"""Serialized host-only session. No query history or lookahead in the admission API."""
from contextlib import contextmanager
from itertools import groupby
import gzip
import json
from pathlib import Path
import tempfile

from adaptive import ClockLease, State, Tap, seal
from closure import Query, bind, digest, project, wire
from experiment2 import trim
from planner import require
from run import stats, delta


class Session:
    """One immutable, whole-source grant. Tool outputs are measurements, never proof."""

    def __init__(self, path, grant, authorize, lane, work, *, screen=True):
        self.path = Path(path).resolve(strict=True)
        self.grant, self.authorize = grant, authorize
        self.lane, self.work, self.screen = lane, work, screen
        self.baseline = None
        self.closed = False
        self.state = self.pending = self.shared = self.full = None
        self.handoff = {}
        require(lane in ("A", "B", "C", "D", "E"), "unknown policy")
        self.guard()
        self.bindings = bind()
        from measurements import tree
        from evidenweft_runtime import relations as r, indexing, dacf_amr
        self.rel, self.index, self.amr = r, indexing, dacf_amr
        self.runtime = tree()
        t = stats()
        self.lease = ClockLease(r, self.path, grant.source)
        self.meta, self.clock = self.lease.snapshot()
        self.probe = delta(t)
        self.binding = digest([self.meta, self.clock])
        self.pts = tuple(row["pts"] for row in self.clock)
        try:
            self._manifest()
            if lane == "A":
                from baseline import Full
                self.baseline = Full(self)
            if lane in ("D", "E"):
                from shared import Shared
                self.start()
                self.shared = Shared(self.state, self.index, screen, self.check)
                if lane == "E":
                    self.shared.prepare()
            self.guard()
        except BaseException:
            # __enter__ has not yielded a task yet. Drop every retained page
            # even if a caller keeps the preparation exception and traceback.
            self.close()
            raise

    def _manifest(self):
        # Exactly the DDEE measurement projection. No invented D1-D6 nominations.
        pool = [dict(pts=p, frame_id=self.rel.frame_id(self.grant.source, i, p,
                     self.meta["time_base"]), in_catalog=False) for i, p in enumerate(self.pts)]
        (self.work/"manifest.json").write_bytes(wire(dict(video_sha256=self.grant.source,
                    time_base=self.meta["time_base"], pool=pool)))

    def check(self):
        require(not self.closed and self.grant.authorized and self.grant.task
                and self.authorize(self.grant) is True, "stale grant")

    def guard(self):
        self.check()
        if hasattr(self, "lease"):
            require(self.lease.stat() == self.lease.identity and
                    digest([self.meta, self.clock]) == self.binding, "source/clock revision")
        require(seal(self.path) == self.grant.source, "source mismatch")

    def close(self):
        self.closed = True
        if self.shared:
            self.shared.close()
        if self.state:
            self.state.close()
        self.shared = self.pending = self.state = self.lease = self.full = None
        self.clock = self.meta = self.pts = self.baseline = None

    def start(self):
        # Never improvise a partial E when planner boundaries are unproved.
        def unavailable():
            raise ValueError("whole native fallback needs a separately admitted full index")
        self.state = State(self.path, self.meta, self.clock, self.grant, unavailable,
                           "warm", clock_lease=self.lease)
        self.state.task.authorize = self.authorize

    def native(self, q, capture=False):
        tap = Tap(self.rel, capture=capture, grant=self.grant)
        retained = ({}, {}) if capture else (None, None)
        receipt = tap.run(self.path, self.work, runtime_root=self.runtime,
                          source_binding=(self.meta, self.clock),
                          bounds_pts=[q.start_pts, q.end_pts], enabled=(q.channel,),
                          enabled_evolution_arms=("R3","R4") if q.channel == "E" else None,
                          shared_rasters=retained[0], shared_grays=retained[1])
        if q.channel == "spatial":
            doc = json.loads((self.work/"routes.json").read_bytes())["domains_by_pts"]
            return doc, dict(spatial_support=len(tap.support))
        doc = json.loads(gzip.decompress((self.work/"measurements.json.gz").read_bytes()))
        if capture:
            trim(retained[0], 64 << 20)
            trim(retained[1], 24 << 20)
            self.pending = (q, tap, doc, *retained)
        return project(doc, q), dict(new=receipt["unique_comparison_roots"], reused=0,
                                     support=len(tap.support))

    def _resume(self):
        if self.pending:
            self.start()
            try:
                self.handoff = self.state.take(*self.pending)
            except (ValueError, MemoryError):
                self.state.close()
                self.guard()
                self.start()
                self.handoff = dict(imported=0, rejected=True)
            self.pending = None

    def promote(self, lane="D"):
        """Host opts into shared execution after paying for a native C observation."""
        try:
            self.guard()
            require(lane in ("D","E") and self.lane=="C" and (self.pending or self.state),
                    "requires an existing C relationship")
            self._resume()
            from shared import Shared
            self.shared = Shared(self.state,self.index,self.screen,self.check)
            prior = self.state.visual
            for kind in ("bgr","gray"):
                src,dst = getattr(prior,kind),getattr(self.shared,kind)
                for key in list(src.map):
                    dst[key] = src[key]
                src.clear()
            self.lane = lane
            if lane == "E":
                self.shared.prepare()
            self.guard()
            return dict(self.handoff)
        except BaseException:
            self.close()
            raise

    def relations(self, q):
        if self.baseline:
            return self.baseline.query(q)
        if self.lane == "B" or (self.lane == "C" and not self.state and not self.pending):
            return self.native(q, self.lane == "C")
        self._resume()
        rows, m, _ = self.state.evaluate(q)
        return rows, dict(new=len(m["new"]), reused=m["reused"], support=len(m["support"]),
                          competition=len(m["competition"]), retained_roots=m["entries"],
                          state_bytes=m["state_bytes"])

    def spatial(self, q):
        # Run *all* support in each original 30-second window. The pinned
        # implementation concatenates these in clock order before projection.
        result, used = {}, 0
        cache = self.shared
        for _, group in groupby(self.clock, key=lambda r:int(r["seconds"]//30)):
            window = list(group)
            inside = [r["pts"] for r in window if q.start_pts <= r["pts"] <= q.end_pts]
            if not inside:
                continue
            self.check()
            ids = [r["frame"] for r in window]
            bgr = {("bgr24",i): cache.bgr[i] for i in ids if i in cache.bgr}
            gray = {i: cache.gray[i] for i in ids if i in cache.gray}
            cache.count["spatial_gray_hits"] += len(gray)
            cache.count["spatial_bgr_hits"] += len(bgr)
            self.rel.compute_relations(self.path,self.work,runtime_root=self.runtime,
                    enabled=("spatial",),source_binding=(self.meta,self.clock),
                    bounds_pts=[inside[0],inside[-1]],shared_rasters=bgr,shared_grays=gray)
            doc = json.loads((self.work/"routes.json").read_bytes())["domains_by_pts"]
            require(not result.keys() & doc.keys() and set(gray)==set(ids), "spatial support")
            result.update(doc)
            used += len(ids)
            for i in ids:
                cache.bgr[i] = bgr["bgr24",i]
                cache.gray[i] = gray[i]
        return result, dict(spatial_support=used)

    def catalogue(self):
        if self.full is None:
            from shared import clone
            build = clone(self.index.index_full_source,
                          probe_source=lambda path:self.lease.use(path,self.grant))
            doc = build(self.path,self.work/"catalogue",runtime_root=self.runtime)
            require(not doc["disabled_dimensions"] and doc["video_sha256"] == self.grant.source
                    and doc["time_base"] == self.meta["time_base"]
                    and tuple(p["pts"] for p in doc["pool"]) == self.pts
                    and doc["source_frame_count"] == doc["sampled_frame_count"] == len(self.pts),
                    "incomplete catalogue")
            self.full = doc
        return self.full

    def locate(self, request, scorer=None):
        """Host-supplied, independent AKS-L scorer. Only exact timeline is shared."""
        from aks_l import Timeline, locate
        try:
            self.guard()
            tb = tuple(map(int,self.meta["time_base"].split("/")))
            exact = Timeline(self.grant.source,0,tb,self.pts,
                             (self.meta["width"],self.meta["height"]))
            require((request["sha256"],request["stream"],tuple(request["time_base"])) ==
                    (exact.sha256,exact.stream,tb), "foreign AKS-L input")
            require(scorer is None or scorer.timeline == exact, "incompatible AKS-L timeline")
            value = locate(request, scorer)
            self.guard()
            return value
        except BaseException:
            self.close()
            raise

    def observe(self, op, lo, hi, *, roi=None):
        """One closed integer PTS request from the host. An error burns the session."""
        try:
            self.guard()
            require(type(lo) is int and type(hi) is int and
                    self.pts[0] <= lo <= hi <= self.pts[-1], "invalid range")
            q = Query(self.grant.source, 0, self.meta["time_base"], lo, hi, op)
            m = {}
            if roi is not None and op != "amr":
                data = None
            elif op == "amr":
                data = self.amr.refine_amr_scope(str(self.path), [lo,hi], roi=roi,
                                                  source_binding=(self.meta, self.clock))
            elif op == "dacf":
                require((lo,hi) == (self.pts[0], self.pts[-1]), "scan uses whole support")
                scan = self.baseline.scan if self.baseline else (self.shared.scan() if self.shared else
                       self.index.low_level_scan(self.path, self.meta, self.clock))
                data = {k:v for k,v in scan.items() if k != "seconds"}
                m["edges"] = len(scan["edges"])
            elif op == "spatial":
                data, m = self.spatial(q) if self.shared else self.native(q)
            elif op in ("full", "gap"):
                require((lo,hi) == (self.pts[0], self.pts[-1]), "whole-source tool")
                doc = self.catalogue()
                if op == "full":
                    data = json.loads((self.work/"catalogue"/"catalog.json").read_bytes())
                else:
                    scan = self.shared.scan() if self.shared else self.index.low_level_scan(
                        self.path, self.meta, self.clock)
                    data = self.amr.plan_dacf_gap(doc,scan)
            elif op in ("R0","R1","R3","R4","E"):
                data, m = self.relations(q)
            else:
                data = None
            self.guard()
            # No aliases to clock, shared edges or native state cross this boundary.
            return dict(data=json.loads(wire(data)), accounting=m,
                        status="UNKNOWN" if data is None else "COMPUTED",
                        outside="NOT_COMPUTED", evidence="NOT_OBSERVED")
        except BaseException:
            self.close()
            raise


@contextmanager
def session(path, grant, authorize, lane="D", **options):
    with tempfile.TemporaryDirectory(prefix="shared-") as directory:
        task = Session(path, grant, authorize, lane, Path(directory), **options)
        try:
            yield task
        finally:
            task.close()
