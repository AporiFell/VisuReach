"""Task-private streaming adapter for the pinned, full-plane DDEE root kernel."""
from collections import Counter
from hashlib import sha256
from itertools import islice
from time import perf_counter_ns
from types import FunctionType

import cv2
import numpy as np

import closure
import sift
from adaptive import LRU, REL, seal
from planner import require

M = 1 << 20


def clone(fn, **deps):
    result = FunctionType(fn.__code__, fn.__globals__ | deps,
                          fn.__name__, fn.__defaults__, fn.__closure__)
    result.__kwdefaults__ = fn.__kwdefaults__
    return result


class Shared:
    """One private recipe namespace per exact clock, stream, revision, task and grant.

    Stock code still chooses all roots, competitors, intermediate frames and joins.
    Replace bulk read with a single ordered support iterator and short-lived pages.
    """
    def __init__(self, state, index, screen, check):
        require(seal(sift.__file__) == "cb588aaef8bbf97f9869f23d8a2680f6c3ce3631467259658b1eb38df6738451",
                "wrong NER screen")
        self.state, self.ix, self.check = state, index, check
        r = state.r
        require(seal(r.__file__) == REL and
                seal(index.__file__) == "d88ea3eab37c8a7c419eba559ed52accb59304cdb46bdea9db765405ae796fac",
                "unreviewed implementation")
        self.size = state.visual.size
        self.bgr = LRU(48*M)
        self.gray = LRU(96*M)
        self.features = LRU(384*M)
        self.tracks = LRU(96*M)
        self.flows = LRU(48*M)
        self.count = Counter()
        self.cached_scan = self.support = None
        self.ordinal = {}
        self.audit = None
        self.extended = False
        self.r = r
        fn = sift.replace(r.source_tracks, self.count, True) if screen else r.source_tracks
        self.source = clone(fn, cv2=self)
        witness = clone(r.witness_pair, track_bank=clone(r.track_bank, cv2=self))
        self.kernel = clone(closure.kernel(r), source_tracks=self.correspondences,
                            fit_point_support=clone(r.fit_point_support, cv2=self),
                            witness_pair=witness)
        task = state.task.task
        task.r.read_rasters = self.schedule
        task.calculate = self.stream

    def __getattr__(self, name):
        return getattr(cv2, name)

    def audit_native(self, so):
        """Optional host-only diagnostic. Always emit frozen Python/OpenCV 5 results."""
        from native import Batch
        require(self.audit is None and not self.count["blocks"], "start before queries")
        self.audit = Batch(so, [], 64, audit=True)

    def finish_audit(self):
        bank, self.audit = self.audit, None
        return bank.finish()

    def prepare(self):
        self.extended = True
        self.gray.limit = 4300*M
        if len(self.state.clock) <= 1200:
            self.bgr.limit = 208*M
        self.scan()

    def scan(self):
        if self.cached_scan is not None:
            self.count["scan_replays"] += 1
            return self.cached_scan
        # The original low_level_scan converts each incoming BGR once. Capture
        # that exact output; consumers never inherit another algorithm's scores.
        owner = self
        class Capture:
            def __getattr__(self, k):
                return getattr(cv2, k)

            def cvtColor(self, bgr, code):
                i = owner.count["scan_frames"]
                if i % 96 == 0:
                    owner.check()
                require(code == cv2.COLOR_BGR2GRAY and
                        bgr.shape == (*owner.size[::-1],3) and bgr.dtype == np.uint8,
                        "incompatible scan recipe")
                if owner.extended and len(owner.state.clock) <= 1200:
                    owner.bgr[i] = bgr
                if i in owner.gray:
                    gray = owner.gray[i]
                    owner.count["relation_to_scan_gray"] += 1
                else:
                    gray = cv2.cvtColor(bgr, code)
                    owner.gray[i] = gray
                owner.count["scan_frames"] += 1
                if owner.extended and len(owner.state.clock) <= 1200:
                    for key in ("gftt", "r0", "sift"):
                        owner.feature(key, i, gray)
                return gray

        fn = clone(self.ix.low_level_scan, cv2=Capture())
        x = fn(self.state.path, self.state.meta, self.state.clock)
        require(x["raster_count"] == len(self.state.clock) == self.count["scan_frames"] and
                len(x["edges"]) == len(self.state.clock)-1, "incomplete DACF scan")
        self.cached_scan = x
        return x

    def feature(self, kind, i, gray):
        key = kind, i
        if key in self.features:
            self.count[kind+"_hits"] += 1
            return self.features[key]
        t = perf_counter_ns()
        if kind == "sift":
            v = self.r._descriptor_frame(gray)
        else:
            v = cv2.goodFeaturesToTrack(gray, {"gftt":300, "r0":240}[kind], 0.012, 4)
        self.count[kind+"_ns"] += perf_counter_ns()-t
        self.count[kind+"_builds"] += 1
        self.features[key] = v
        return v

    def goodFeaturesToTrack(self, gray, cap, quality, distance):
        require((cap,quality,distance) == (240,0.012,4), "unknown R0 input")
        return self.feature("r0",self.ordinal[id(gray)],gray)

    def calcOpticalFlowPyrLK(self, a,b,points,dst,**kw):
        win = kw["winSize"][0]
        require(dst is None and win in (13,15) and kw == dict(winSize=(win,win),maxLevel=2)
                and points.dtype == np.float32, "unexpected flow")
        if self.audit is not None:
            return self.audit.calcOpticalFlowPyrLK(a,b,points,dst,**kw)
        # Even for the same pair, a different point order, direction or window
        # requires a real LK call. Store only well-defined outputs for reuse.
        key = (self.ordinal[id(a)],self.ordinal[id(b)],win,points.shape,
               points.strides,sha256(points.tobytes()).digest())
        if key in self.flows:
            self.count["lk_hits"] += 1
            return self.flows[key]
        t = perf_counter_ns()
        v = cv2.calcOpticalFlowPyrLK(a,b,points,None,**kw)
        self.count["lk_ns"] += perf_counter_ns()-t
        self.count["lk_calls"] += 1
        self.flows[key] = v
        return v

    def correspondences(self, grays, i,j,local,mutual,elapsed):
        key = i,j,elapsed
        if key in self.tracks:
            self.count["track_hits"] += 1
            a,b,err,methods,n = self.tracks[key]
            return a,b,err,methods,dict(lk=int(n[0]),mutual_sift=int(n[1]))
        owner = self
        class Features:
            def __contains__(self, k):
                return True  # lazy exact frame materialization on __getitem__

            def __getitem__(self, k):
                kind, idx = k
                require(kind in ("gftt","sift") and idx in (i,j), "foreign detector")
                return owner.feature(kind,idx,grays[idx])

        a,b,err,methods,counts = self.source(grays,i,j,Features(),mutual,elapsed)
        self.tracks[key] = a,b,err,methods,np.array([counts["lk"], counts["mutual_sift"]])
        self.count["track_builds"] += 1
        return a,b,err,methods,counts

    def schedule(self,path,size,ids):
        require(self.support is None and path == self.state.path and size == self.size
                and ids == sorted(set(ids)), "unbound support")
        self.support = ids
        # No rasters delivered here. Consume exactly these IDs inside stream().
        return {}, sum(i not in self.gray for i in ids)

    def stream(self,clock,points,pairs,empty,pane,save):
        ids, self.support = self.support, None
        require(not empty and ids is not None and list(pairs)==sorted(pairs), "unordered request")
        pinned = {i:self.gray[i] for i in ids if i in self.gray}
        missing = [i for i in ids if i not in pinned]
        self.count["gray_hits"] += len(pinned)
        if self.cached_scan is not None:
            self.count["scan_resident_hits"] += len(pinned)
        frames = self.ix.raster_stream(self.state.path,self.size,len(missing),
                                        ordinals=missing) if missing else iter(())
        def materialize():
            for i in ids:
                if i in pinned:
                    g = pinned.pop(i)
                else:
                    b = next(frames)
                    self.bgr[i] = b
                    g = cv2.cvtColor(b,cv2.COLOR_BGR2GRAY)
                    self.gray[i] = g
                    self.count["relation_emitted"] += 1
                yield i,g
            require(next(frames,None) is None, "excess raster")

        stream = materialize()
        pages = {}
        cursor = iter(pairs)
        pos = 0
        try:
            while block := list(islice(cursor,96)):
                self.check()
                first = block[0][0]
                last = max(j for _,j in block)
                pages = {i:g for i,g in pages.items() if i >= first}
                while pos < len(ids) and ids[pos] <= last:
                    i,g = next(stream)
                    pos += 1
                    pages[i] = g
                self.count["page_peak"] = max(self.count["page_peak"],len(pages))
                self.count["blocks"] += 1
                self.ordinal = {id(g):i for i,g in pages.items()}
                if self.audit is not None:
                    self.audit.frame_ids = self.ordinal
                self.kernel(clock,points,{e:pairs[e] for e in block},pages,pane,save)
            require(pos == len(ids) and next(stream,None) is None, "short raster iterator")
        finally:
            self.ordinal.clear()
            if hasattr(frames,"close"):
                frames.close()

    def snapshot(self):
        return dict(self.count, **{k:[q.n,q.peak,q.evictions] for k,q in
                    zip(("bgr","gray","features","tracks","flows"),
                        (self.bgr,self.gray,self.features,self.tracks,self.flows))})

    def close(self):
        for cache in (self.bgr,self.gray,self.features,self.tracks,self.flows):
            cache.clear()
        self.cached_scan = self.support = self.state = None
        if self.audit is not None:
            self.audit.pending = None
            self.finish_audit()
        self.ordinal.clear()
