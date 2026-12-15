"""QCSF-6 v1. One trusted immutable grant, one provider conversation, one exit."""
import argparse
from collections import Counter
from contextlib import ExitStack
import importlib.util
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Lock
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
Q5 = HERE.parent/"aks-l-qcsf5"
sys.path.insert(0, str(Q5))
from host import Runtime, Limits, trace, LiveMCP, q4
from live_mcp import require, source_digest
from integrated import ROLES, stamp
from adapters import RuntimeAdapters
from measurements import Measures, decode_query, retrieve
import sampling

ABI = "qcsf-6/1"
BASE = "6418af99c405e810a7e84f4d4a66b6938c93892f"
CAPABILITIES = dict(ROLES,
    navigation="Native catalog / wave / change / evidence / graph / triggers metadata; no images.",
    full="EvidenWeft D1–D6 with every real source timestamp, paged nominations.",
    dacf="Experimental cumulative change gap advisory, no automatic inspection.",
    relations="R0/R1/R3/R4, spatial and discrete evolution measurements; not physical continuity.",
    fine="Bounded exact PTS AMR with measurement over complete supporting windows; optional native ROI.",
    retrieve="PrediLoom structured requirements applied to static capability descriptions, not frames.",
    grid="Plan explicit equal, nested, incremental or focused sample addresses. Not evidence.",
    subtitle="Isolated rc.5 subtitle-only metadata; not an observation or audio transcript.")
MEASURE = {"full","dacf","relations","fine"}


def navigation(mcp, req):
    q = decode_query(req, {"mode","cursor","dimension","start","end","signal","frame_id","order"})
    mode = q.pop("mode", "catalog")
    k = req["limit"]
    require(k <= 30 and all(type(q[t]) in (int,float) and math.isfinite(q[t])
                            for t in ("start","end") if t in q), "invalid page or time")
    allowed = {"catalog":{"dimension","order"}, "wave":{"signal"}, "change":{"dimension"},
               "evidence":{"dimension"}, "triggers":set(), "graph":{"frame_id"}}
    keys = {"cursor"} if mode=="graph" else {"start","end","cursor"}
    require(q.keys() <= keys | allowed[mode], "unsupported mode parameters")
    if "dimension" in q:
        require(q["dimension"] in (("D2","D3","D4","D5") if mode=="change"
                            else ("D1","D2","D3","D4","D5","D6")), "invalid dimension")
    if mode=="catalog":
        q["mode"] = q.pop("order","earliest")
        require(q["mode"] in ("earliest","latest","overview"), "invalid order")
    if mode=="wave":
        require(q.get("signal","all") in ("all","rise","fall","peak","gap","plateau","equal_height_change"),
                "invalid wave selector")
    if mode=="graph":
        require(type(q["frame_id"]) is str and q["frame_id"].startswith(mcp.sha+":")
                and len(q["frame_id"]) <= 160, "invalid graph root")
    names = dict(catalog="catalog_search", wave="wave_query", change="change_search",
                 evidence="evidence_search", triggers="change_triggers", graph="evidence_graph")
    with mcp._lock:
        mcp._open(req)
        block, = mcp._tool(names[mode], page_size=k, **q)
        mcp._validate(req)
        text = block["text"]
        rows = {}
        if mode in ("catalog","wave"):
            require(mcp.sha in text and "current_source" in text, "unbound catalogue")
            payload = text
            if mode=="catalog":
                for p,i in re.findall(r"pts=(-?\d+) source_frame=(\d+)", text):
                    rows[i] = dict(id=i,ordinal=int(i),pts=int(p),selected=True)
        else:
            data = json.loads(text)
            # Only publish the requested page, never the host's private
            # result handles, full trigger candidate list or filenames.
            payload = {key:data[key] for key in ("items","matched","next_cursor","total",
                       "candidate_count","supported_for_investigation","metadata_only","scope","status")
                       if key in data}
            if mode in ("change","evidence","graph"):
                for row in data["items"]:
                    item = row["endpoint"] if mode=="graph" else row
                    if not item:
                        continue
                    n,p = item["source_frame"],item["pts"]
                    require(item["frame_id"]==f"{mcp.sha}:{n}:{p}:{mcp.time_base}", "unbound navigation")
                    rows[str(n)] = dict(id=str(n), ordinal=n, pts=p, selected=True, frame_id=item["frame_id"])
        require(len(rows)<=k, "excess proposals")
        return dict(status="UNKNOWN", candidates=list(rows.values()), origin=names[mode],
                    metadata_only=True, page=payload, time_base=mcp.time_base, stream=0)


def grid(adapter, req):
    q = decode_query(req, {"method","levels","focus"})
    levels = q["levels"]
    require(1 <= len(levels) <= 32 and levels[-1] <= min(256, req["limit"]), "grid exceeds reservation")
    require(q["method"]=="focused" or "focus" not in q, "focus only for focused method")
    with adapter.lock:
        try:
            adapter._guard()
            clock = adapter._clock()
            require(type(adapter.duration) is int and adapter.duration>0, "missing last duration")
            span = clock.pts[0], clock.pts[-1]+adapter.duration
            supports = sampling.plan(q["method"], tuple(enumerate(clock.pts)), span,
                                     levels, focus=q.get("focus", ()))
            adapter._guard()
            return dict(status="UNKNOWN", candidates=[dict(id=str(i),ordinal=i,pts=p,selected=True)
                        for i,p in supports[-1]], levels=levels, supports=supports,
                        stream=clock.stream,time_base=clock.time_base,planned_only=True)
        finally:
            if not adapter.reuse:
                adapter._clear()


def kernel(rows, queries, *, binary=None, binary_sha256=None):
    """Isolated integer pilot ABI, caller-owned records, no video observations."""
    spec = importlib.util.spec_from_file_location("_pilot_q6", HERE.parent/"aks-l-rust/rust/reference.py")
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
    data = pilot.encode(rows, queries)
    parsed = pilot.parse(data)
    expected = pilot.solve(*parsed)
    if binary is None:
        return expected
    exe = Path(binary).resolve(strict=True)
    require(source_digest(exe) == binary_sha256, "unverified pilot executable")
    proc = subprocess.run([exe], input=data, capture_output=True, timeout=30, check=True)
    result = list(pilot.RESULT.iter_unpack(proc.stdout))
    require(result == expected, "kernel disagreement")
    return result


class Checkpoint:
    def __init__(self, path, grant, *, allowed_root, enable, ew_root=None, pl_root=None,
                 weights=None, aks_root=None, grid=8, capacity=4<<20, reuse=True, observer=True,
                 feature_bytes=16<<20, aligned=True, authorize=None, replacements=None,
                 parallel_safe=()):
        require(__debug__, "assertions required")
        self.root = Path(allowed_root).resolve(strict=True)
        self.path = Path(path).resolve(strict=True)
        self.grant = {k:grant[k] for k in ("task_id","source","scope")}
        require(self.root.is_dir() and self.path.is_file() and self.path.is_relative_to(self.root)
                and all(type(v) is str and v.strip() for v in self.grant.values()), "invalid grant")
        self.names = tuple(enable)
        self.selected = set(self.names)
        require(len(self.names)==len(self.selected) and self.selected <= CAPABILITIES.keys(), "invalid registry")
        self.replacements = dict(replacements or {})
        require(self.replacements.keys() <= self.selected, "unregistered replacement")
        # Q5 adapters and MCP each serialize their own mutable state. Only
        # independent families may overlap. Never parallelize unvetted changes.
        self.parallel_safe = tuple(parallel_safe)
        safe = (ROLES.keys() | {"navigation","grid"}) - self.replacements.keys()
        require(set(self.parallel_safe) <= self.selected & safe, "unsafe parallel request")
        self._metrics_lock = Lock()
        self.observer = observer
        self.authorize = authorize
        self.identity = stamp(self.path)
        self.ew = Path(ew_root).resolve(strict=True) if ew_root else None
        self.pl = Path(pl_root).resolve(strict=True) if pl_root else None
        self.options = dict(grid=grid, capacity=capacity, feature_bytes=feature_bytes, aligned=aligned,
                            reuse=reuse, ew_root=self.ew, pl_root=self.pl, aks_root=aks_root, weights=weights)
        self.used = self.active = self.entered = self.revoked = False
        self.stack, self.metrics = ExitStack(), Counter()
        self.live = self.adapters = self.measures = self.text = None
        self.substats = {}

    def _valid(self, req):
        try:
            ok = (not self.revoked and all(req.get(k)==v for k,v in self.grant.items())
                and self.path.resolve(strict=True)==self.path and stamp(self.path)==self.identity
                and (self.authorize is None or self.authorize(dict(req)) is True))
        except Exception:
            ok = False
        if not ok:
            self.revoked = True
        return ok

    def __enter__(self):
        require(not self.entered, "one context per task")
        self.entered = True
        require(self._valid(self.grant) and source_digest(self.path)==self.grant["source"]
                and self._valid(self.grant), "source pin or authorization changed")
        names = self.selected - self.replacements.keys()
        try:
            self.ops, self.costs = {}, {}
            if names & ((ROLES.keys()-{"overview"}) | {"grid"}):
                self.adapters = self.stack.enter_context(RuntimeAdapters(self.path, self.grant, **self.options))
                self.adapters.restrict(names)
                self.ops.update(self.adapters.algorithms())
                self.costs.update(self.adapters.costs())
                self.ops["grid"] = lambda req: grid(self.adapters, req)
                self.costs["grid"] = dict(samples=0, features=0)
            if self.observer or names & {"overview","navigation"}:
                self.live = self.stack.enter_context(LiveMCP(self.path, self.grant["source"], self.root))
                self.ops.update(overview=self.live.overview, navigation=lambda r: navigation(self.live,r))
                for name in ("overview","navigation"):
                    self.costs[name] = lambda req: dict(samples=req["limit"], features=0)
            if names & MEASURE and self.ew:
                tmp = self.stack.enter_context(tempfile.TemporaryDirectory(prefix="q6-ew-"))
                self.measures = Measures(self.path, self.grant["source"], self.ew, Path(tmp),
                                         self.metrics, self.options["reuse"])
                for name in MEASURE:
                    self.ops[name] = self.measures.run
                # No fabricated sparse reservation for whole-window work.
            if self.pl:
                self.ops["retrieve"] = lambda req: retrieve(req, self.pl)
                self.costs["retrieve"] = dict(samples=0, features=0)
            if self.ew and self.pl:
                self.ops["subtitle"] = self._subtitle
                self.costs["subtitle"] = dict(samples=0, features=0)
            self.roles = dict(CAPABILITIES)
            for name, (op,cost,description) in self.replacements.items():
                require(callable(op) and type(description) is str and description, "invalid replacement")
                self.ops[name], self.costs[name], self.roles[name] = op,cost,description
            require(self.selected <= self.ops.keys(), "selected capability lacks dependencies")
            self.active = True
            return self
        except BaseException:
            self.stack.close()
            raise

    def _subtitle(self, req):
        if self.text is None:
            from rc5_subtitle import subtitle
            self.text, self.substats = self.stack.enter_context(
                subtitle(self.root, self.path, self.grant, self.ew, self.pl))
        return self.text(req)

    def _dispatch(self, req):
        name = req["algorithm"]
        start = perf_counter_ns()
        with self._metrics_lock:
            self.metrics[name+"_calls"] += 1
        try:
            out = self.ops[name](req)
            size = len(q4._encode(out).encode())
            with self._metrics_lock:
                self.metrics[name+"_reply_bytes"] += size
            return out
        except Exception:
            with self._metrics_lock:
                self.metrics[name+"_errors"] += 1
            raise
        finally:
            with self._metrics_lock:
                self.metrics[name+"_call_ns"] += perf_counter_ns()-start

    def run(self, question, provider, *, limits=Limits(), mode="external"):
        require(self.active and not self.used, "one provider session per context")
        self.used = True
        task = dict(self.grant, question=question, observer=bool(self.observer), abi=ABI)
        host = Runtime(task, {n:self._dispatch for n in self.names}, authorize=self._valid,
                       catalog={n:self.roles[n] for n in self.names}, costs=self.costs, limits=limits,
                       parallel_safe=self.parallel_safe, verify=self.live.verify if self.observer else None,
                       image=self.live.image if self.observer else None)
        return host.run(provider, mode=mode)

    def native(self, commands, *, limits=Limits()):
        """Trusted 0.6 native measurement route, never a discovery side effect."""
        require(self.active and not self.used, "one request per grant")
        self.used = True
        from native_tools import native
        return native(self, commands, limits)

    def batch(self, addresses, *, time_base, queries=(), limits=Limits()):
        """One trusted explicit rc.5 request instead of a provider conversation."""
        require(self.active and not self.used, "one request per grant")
        self.used = True
        from native_batch import grouped
        return grouped(self, addresses, time_base, queries, limits)

    def artifact(self, call_id, name):
        """Trusted host only: read unmodified measurements while this grant remains live."""
        require(self.active and self.measures is not None and self._valid(self.grant)
                and source_digest(self.path)==self.grant["source"], "not authorized")
        files = dict(full={"receipt.json","catalog.json","wave.json"}, fine={"catalog.json"},
                     dacf={"scan.json","gap.json"},
                     relations={"measurements.json.gz","routes.json","relations-receipt.json"})
        folder, req = self.measures.artifacts[call_id]
        require(name in files[req["algorithm"]] and self._valid(req), "unknown or denied artifact")
        data = (folder / name).read_bytes()
        require(self._valid(req) and self._valid(self.grant), "revoked")
        return data

    def stats(self):
        return dict(adapters=self.adapters.stats() if self.adapters else {},
                    mcp=self.live.stats() if self.live else {}, subtitle=dict(self.substats),
                    extensions=dict(self.metrics))

    def __exit__(self, *exc):
        self.active = False
        self.stack.__exit__(*exc)
        self.measures = self.text = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("media","root","ew","pl","weights","aks"):
        parser.add_argument("--"+key, type=Path, required=key in ("media","root"))
    for key in ("sha","task","scope","question","enable"):
        parser.add_argument("--"+key, required=True)
    parser.add_argument("--no-observer", action="store_true")
    parser.add_argument("--context-images", type=int, default=0)
    parser.add_argument("--context-bytes", type=int, default=262144)
    args = parser.parse_args()
    grant = dict(task_id=args.task, source=args.sha, scope=args.scope)
    with Checkpoint(args.media, grant, allowed_root=args.root, enable=args.enable.split(","),
                    ew_root=args.ew, pl_root=args.pl, weights=args.weights, aks_root=args.aks,
                    observer=not args.no_observer) as runtime:
        report = runtime.run(args.question, q4.JsonLinesProvider(sys.stdin, sys.stdout),
                    limits=Limits(context_images=args.context_images, context_bytes=args.context_bytes))
    # Fixed-size protocol status, no private history, task fields, content or receipts.
    print(json.dumps(dict(abi=ABI, closed=True, status=report["status"])))


if __name__=="__main__":
    main()
