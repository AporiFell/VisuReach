"""Live, task-private Q5 adapters. No archive reads, downloads, grant creation or originals."""
from collections import Counter
import hashlib
import importlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from threading import RLock
from time import perf_counter_ns as ns

BASE = Path(__file__).resolve().parents[2]
for name in ("aks-l-qcsf", "aks-l-qcsf2"):
    sys.path.append(str(BASE / name))
import aks_l
from reuse.session import _LRU, _stat

EW = "323df669bb806984e18c25b3a75756504d646491"
PL = "9e212088c930bce2e02d24ef74dbc337ab0a0726"
SEMANTIC = {"qcsf", "aks", "events"}


def require(ok):
    if not ok:
        raise ValueError("invalid Q5 request, binding, pinned dependency, or source")


def checkout(root, pin, modules):
    root = Path(root).resolve(strict=True)
    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args], text=True).strip()
    require(git("rev-parse", "HEAD") == pin and not git(
        "status", "--porcelain", "--untracked-files=all", "--", *modules))
    sys.path.append(str(root))
    for name in modules:
        package = importlib.import_module(name)
        require(Path(package.__file__).resolve().is_relative_to(root))
    return root


def unique(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def params(req, grid):
    s = req["query"]
    q = json.loads(s,object_pairs_hook=unique) if s.lstrip().startswith("{") else {"text": s}
    require(isinstance(q, dict) and set(q) <= {"points","grid","text","texts","goals","bounds_pts","roi"})
    require(not ("points" in q and "grid" in q) and not ("texts" in q and "text" in q))
    require(not ({"bounds_pts","roi"} & q.keys()) or req["algorithm"]=="amr")
    require("goals" not in q or req["algorithm"]=="prediloom")
    if "points" in q:
        ids = q["points"]
        require(type(ids) is list and len(ids) > 0 and all(type(i) is int and i >= 0 for i in ids)
                and ids == sorted(set(ids)))
        n = len(ids)
    else:
        n = q.get("grid", grid)
    require(type(n) is int and 0 < n <= 256)
    return q, n


def cost(req, grid):
    q, n = params(req, grid)
    if req["algorithm"] == "prediloom":
        return {"samples": 0, "features": 0}
    return {"samples": n, "features": n * len(q.get("texts",[None])) if req["algorithm"] in SEMANTIC else 0}


class RuntimeAdapters:
    """Host must already authorize this immutable local full-source file, scope and stream.

    One instance per task and grant generation. The host rechecks permissions
    around each call and closes the instance on revocation. No path in query.
    """
    def __init__(self, path, grant, *, ew_root=None, pl_root=None, aks_root=None,
                 weights=None, grid=16, capacity=4<<20, reuse=True, feature_bytes=16<<20, aligned=False):
        self.path = Path(path).resolve(strict=True)
        self.grant = {k: grant[k] for k in ("task_id","source","scope")}
        require(all(type(x) is str and x for x in self.grant.values()) and
                re.fullmatch("[0-9a-f]{64}", self.grant["source"]) and self.path.is_file())
        self.grid, self.reuse, self.aligned = grid, reuse, aligned
        self.capacity, self.feature_bytes = capacity, feature_bytes
        self.lock, self.closed = RLock(), False
        self.ew_root, self.pl_root, self.aks_root = ew_root, pl_root, aks_root
        self.weights = None if weights is None else Path(weights).resolve(strict=True)
        self.loaded = set()
        self._keys = ["delta"]
        if ew_root:
            self._keys += ["ew","amr"]
        if pl_root:
            self._keys += ["prediloom"]
        if weights:
            self._keys += ["qcsf","events"]
            if aks_root:
                self._keys += ["aks"]
        self.m = Counter({k: 0 for k in (
            "probes","decoder_starts","frames_walked","decoded_frames","image_encodings",
            "model_loads","clock_hits","rgb_hits","read_bytes","hash_checks","decode_ns",
            "probe_ns","feature_hits","text_encodings","wire_bytes","selector_starts",
            "feature_misses","rgb_misses","locator_calls","vision_ns","preprocess_ns",
            "hash_ns","clock_frames","diagnostic_bytes","model_ns","pair_calls","field_pairs")})
        self._clear()

    def _clear(self):
        self.rgb = _LRU(self.capacity, "rgb")
        self.features = _LRU(self.feature_bytes, "feature")
        self.text = _LRU(1 << 20, "text")
        self.timeline = self.model = self.identity = None

    def __enter__(self):
        return self

    def close(self):
        with self.lock:
            self.closed = True
            self._clear()

    def __exit__(self, *exc):
        self.close()

    def stats(self):
        with self.lock:
            return dict(self.m, rgb_bytes=self.rgb.used, feature_bytes=self.features.used,
                        text_bytes=self.text.used)

    def restrict(self, names):
        """Narrow before first use, including the planner's action set. Cannot re-enable."""
        with self.lock:
            require(not self.closed and not self.m["locator_calls"])
            enabled = set(names)
            self._keys = [name for name in self._keys if name in enabled]
            return self

    def algorithms(self):
        return {name: lambda req, name=name: self._call(req,name) for name in self._keys}

    def costs(self):
        return {name: lambda req: cost(req,self.grid) for name in self._keys}

    def _guard(self):
        t = ns()
        before = _stat(self.path)
        with self.path.open("rb") as fp:
            require(hashlib.file_digest(fp, "sha256").hexdigest() == self.grant["source"])
        require(before == _stat(self.path))
        stamp = (before, *(_stat(Path(shutil.which(cmd))) for cmd in ("ffmpeg","ffprobe")))
        if self.identity is None:
            self.identity = stamp
        require(self.identity == stamp)
        self.m["hash_checks"] += 1
        self.m["hash_ns"] += ns()-t

    def _clock(self):
        if self.timeline is not None:
            self.m["clock_hits"] += 1
            return self.timeline
        t = ns()
        raw = subprocess.check_output([
            "ffprobe","-v","error","-protocol_whitelist","file","-select_streams","v",
            "-show_entries","stream=index,time_base,width,height:stream_side_data=rotation:frame=pts,duration,width,height",
            "-of","json",str(self.path)], timeout=300)
        self.m["probes"] += 1
        self.m["read_bytes"] += len(raw)
        d = json.loads(raw)
        stream, = d["streams"]
        size = stream["width"],stream["height"]
        frames = d["frames"]
        require(stream["index"] == 0 and not any(v.get("rotation",0) for v in stream.get("side_data_list",[]))
                and all((f["width"],f["height"]) == size for f in frames))
        pts = tuple(f["pts"] for f in frames)
        self.timeline = aks_l.Timeline(self.grant["source"], stream["index"],
                            tuple(map(int,stream["time_base"].split("/"))), pts, size)
        self.duration = frames[-1].get("duration")
        self.m["probe_ns"] += ns()-t
        self.m["clock_frames"] += len(pts)
        return self.timeline

    def _images(self, ids):
        """Batch all missing addresses. Count actual preselect filter frames, not hidden GOP work."""
        import numpy as np
        tl = self.timeline
        w,h = tl.size
        stride = w*h*3
        require(stride*len(ids) <= 128 << 20)
        found = {i:self.rgb.get(i,self.m) for i in ids}
        missing = [i for i,r in found.items() if r is None]
        if missing:
            start = ns()
            expr = "+".join(f"eq(n\\,{i})" for i in missing)
            cmd = ["ffmpeg","-hide_banner","-nostats","-xerror","-copyts","-threads","1",
                   "-filter_threads","1","-noautorotate","-protocol_whitelist","file","-i",str(self.path),
                   "-map",f"0:{tl.stream}","-vf","showinfo=checksum=0,select="+expr+",format=rgb24",
                   "-frames:v",str(len(missing)),"-fps_mode","passthrough","-f","rawvideo","-"]
            result = subprocess.run(cmd,capture_output=True,check=True,timeout=300)
            raw = result.stdout
            walked = re.findall(rb"\[Parsed_showinfo_0 @ [^]]+\] n:\s*(\d+) pts:\s*(-?\d+)", result.stderr)
            require(len(raw)==len(missing)*stride and len(walked) > missing[-1] and
                    all(int(i)==index and int(p)==tl.pts[index] for index,(i,p) in enumerate(walked)))
            self.m["decoder_starts"] += 1
            self.m["decoded_frames"] += len(missing)
            self.m["frames_walked"] += len(walked)
            self.m["read_bytes"] += len(raw)
            self.m["diagnostic_bytes"] += len(result.stderr)
            for j,i in enumerate(missing):
                rgb = np.frombuffer(raw[j*stride:(j+1)*stride], dtype=np.uint8).reshape(h,w,3)
                found[i] = rgb
                self.rgb.put(i,rgb,stride,self.m)
            self.m["decode_ns"] += ns()-start
        return [found[i] for i in ids]

    def _plan(self, q, req):
        if "pl" not in self.loaded:
            checkout(self.pl_root,PL,["pl03","pl02","prediloom"])
            self.loaded.add("pl")
        from pl03.protocol import Action
        from pl03.planning import select
        goals = q.get("goals", ["change","distance"])
        require(type(goals) is list and all(type(g) is str for g in goals))
        operations = {"delta":({"change"},{"rgb","thumb"}), "ew":({"change","distance"},{"rgb","flow"}),
                      "amr":({"scope"},{"clock"}), "qcsf":({"semantic"},{"rgb","clip"}),
                      "events":({"event"},{"rgb","clip","group"}), "aks":({"split"},{"rgb","clip","selector"})}
        actions = [Action(name,frozenset(g),frozenset(ops)) for name,(g,ops) in operations.items()
                   if name in self._keys]
        costs = {op:1 for a in actions for op in a.operations}
        picked = select(actions, frozenset(goals), min(req["limit"],len(actions)), costs, method="joint")
        return [], dict(plan=[a.name for a in picked], declarations=goals, predictions_only=True)

    def _surface(self, name, q, ids, k):
        import numpy as np
        t = self.timeline
        pts = t.pts
        if name == "delta":
            # Q3 collect.thumbnail + ChangeTap.changes: exact centered grid; no semantic model.
            images = self._images(ids)
            w,h = t.size
            x = ((2*np.arange(32)+1)*w)//64
            y = ((2*np.arange(18)+1)*h)//36
            tiles = np.stack([f[y[:,None],x,:] for f in images]).astype(np.int16)
            change = np.abs(np.diff(tiles, axis=0)).sum((1,2,3))
            rows = [dict(ordinal=i, pts=pts[i], previous=ids[j], rgb_delta=int(change[j]))
                    for j,i in enumerate(ids[1:])]
            return sorted(rows, key=lambda r:-r["rgb_delta"])[:k], {"first_delta":None}
        if "ew" not in self.loaded:
            checkout(self.ew_root,EW,["p1","evidenweft_runtime"])
            self.loaded.add("ew")
        import evidenweft_runtime as ew
        tb = "/".join(map(str,t.time_base))
        if name == "amr":
            bounds = q.get("bounds_pts",[pts[ids[0]],pts[ids[-1]]])
            require(len(bounds)==2 and all(type(p) is int for p in bounds)
                    and pts[0] <= bounds[0] <= bounds[1] <= pts[-1])
            roi = q.get("roi")
            require(roi is None or (len(roi)==4 and all(type(x) is int for x in roi)))
            info = dict(sha256=t.sha256, time_base=tb, width=t.size[0], height=t.size[1])
            clock = [dict(pts=p, frame=i) for i,p in enumerate(pts)]
            arm = ew.refine_amr_scope(str(self.path),bounds,roi=roi,level="nested" if roi else "time",
                                      scope_id=self.grant["scope"],source_binding=(info,clock))
            eligible = [r["frame"] for r in arm["candidate_frames"]]
            if "points" in q:
                eligible = sorted(set(eligible).intersection(ids))
            selected = aks_l.broad(pts, eligible, bounds[0],bounds[1]+1,min(k,len(ids)))
            return [dict(ordinal=i,pts=pts[i],roi=roi) for i in selected], dict(
                    bounds_pts=bounds, scope_frames=len(eligible), automatic_attachments=arm["automatic_attachments"])
        import cv2
        from p1.core import Parameters, pair_metrics
        gray = [cv2.cvtColor(a,cv2.COLOR_RGB2GRAY) for a in self._images(ids)]
        rows = []
        for j,(i,l) in enumerate(zip(ids,ids[1:])):
            status, findings = ew.fit_point_support(gray[j],gray[j+1])
            change = pair_metrics(gray[j],gray[j+1],Parameters())
            roots = [ew.frame_id(t.sha256,idx,pts[idx],tb) for idx in (i,l)]
            record = dict(status=status, findings=findings, change=change)
            link = ew.link_observation(record,"R0",roots[0],l,roots)
            rows.append(dict(ordinal=l,pts=pts[l],previous=i,route=link))
        self.m["pair_calls"] += len(rows)
        return sorted(rows,key=lambda r:-r["route"]["measurement"]["change"]["raw_mad"])[:k], dict(
            pairs=len(rows),physical_identity="unknown")

    def _call(self, req, name):
        with self.lock:
            require(not self.closed and name in self._keys and all(req[k]==v for k,v in self.grant.items()) and
                    req["algorithm"]==name and type(req["limit"]) is int and 0 < req["limit"] <= 256)
            q,n = params(req,self.grid)
            k = req["limit"]
            before = self.m.copy()
            try:
                self._guard()
                self.m["locator_calls"] += 1
                self.m[name+"_calls"] += 1
                if name == "prediloom":
                    rows, extra = self._plan(q,req)
                    ids = []
                else:
                    t = self._clock()
                    if "points" in q:
                        ids = q["points"]
                        require(ids[-1] < len(t.pts))
                    else:
                        require(type(self.duration) is int and self.duration>0)
                        ids = aks_l.broad(t.pts,list(range(len(t.pts))),t.pts[0],t.pts[-1]+self.duration,n)
                    if name in SEMANTIC:
                        from .semantic import run
                        rows, extra = run(self,name,q,ids,n,k)
                    else:
                        rows, extra = self._surface(name,q,ids,k)
                    extra.update(stream=t.stream,time_base=list(t.time_base),support=ids)
                for row in rows:
                    row.update(id=str(row["ordinal"]),selected=True)
                self._guard()
                output = dict(status="UNKNOWN",candidates=rows,proposal_only=True,
                              binding=dict(self.grant,query=req["query"],algorithm=name),
                              **extra)
                self.m["wire_bytes"] += len(aks_l.wire(output))
                output["metrics"] = dict(self.m-before)
                return output
            except BaseException:
                self._clear()
                raise
            finally:
                if not self.reuse:
                    self._clear()
