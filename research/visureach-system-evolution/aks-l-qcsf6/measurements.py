"""Task-private live EvidenWeft and PrediLoom adapters. No persisted outputs as inputs."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from threading import RLock
from time import perf_counter_ns

from adapters import EW, PL, checkout, unique
from live_mcp import REPO, TREE, PLUGIN, require

# Upstream all_real_pts temporarily instruments module functions; OpenCV thread
# settings and import paths are process-global. Do not overlap this in one process.
external_lock = RLock()


def decode_query(req, keys):
    q = json.loads(req["query"], object_pairs_hook=unique)
    require(type(q) is dict and q.keys() <= set(keys), "invalid options")
    require(1 <= req["limit"] <= 256, "invalid page size")
    cursor = q.get("cursor", 0)
    require(type(cursor) is int and cursor >= 0, "invalid cursor")
    return q


def load(file):
    return json.loads(file.read_bytes())


def tree():
    def git(*args):
        return subprocess.check_output(["git", "-C", REPO, *args], text=True).strip()
    require(git("rev-parse", "HEAD:"+PLUGIN) == TREE and not git(
        "status", "--porcelain", "--untracked-files=all", "--", PLUGIN), "host pin mismatch")
    return REPO / PLUGIN


def retrieve(req, pl_root):
    """Static capability descriptions, not archived outputs or video matches."""
    q = decode_query(req, {"questions", "excluded"})
    with external_lock:
        root = checkout(pl_root, PL, ["prediloom"])
        rel = "data/pl01/visureach_capabilities.json"
        raw = subprocess.check_output(["git", "-C", root, "show", PL+":"+rel])
        doc = json.loads(raw)
        from prediloom.retrieval import CapabilityCatalog, RequirementForm, retrieve_candidates
        names = tuple(doc["predicates"])
        # Treat conditional as uncertain when those conditions are not supplied.
        profiles = []
        for row in doc["capabilities"]:
            by_name = dict(zip(names, row["attributes"], strict=True))
            profiles.append(dict(id=row["id"], attributes=[n for n,v in by_name.items() if v==1],
                                 unknown_attributes=[n for n,v in by_name.items() if v in (None,"C")]))
        catalog = CapabilityCatalog.from_profiles(names, profiles)
        require(type(q.get("questions", [])) is list and type(q.get("excluded", [])) is list
                and all(type(c) is dict and c.keys() <= {"terms","operator","answer"}
                        and type(c["terms"]) is list for c in q.get("questions", [])), "invalid form")
        form = RequirementForm.from_dict(q, valid_attributes=names)
        hits = retrieve_candidates(catalog, form)
        return dict(status="UNKNOWN", candidates=[], advisory_only=True, form=q,
                    catalog_pin=sha256(raw).hexdigest(), predicates=doc["predicates"],
                    matches=list(hits.matches), possible=list(hits.possible_with_unknown),
                    catalog_scope=doc["scope"], conditional="unknown; not an executable recommendation")


def page(rows, q, k):
    start = q.get("cursor", 0)
    end = start + k
    return rows[start:end], end if end < len(rows) else None


def nomination_page(folder, q, k, digest, allowed_pts=None):
    rows = load(folder/"catalog.json")["frames"]
    if allowed_pts is not None:
        rows = [r for r in rows if r["pts"] in allowed_pts]
    dim = q.get("dimension")
    if dim is not None:
        require(dim in ("D1","D2","D3","D4","D5","D6"), "invalid dimension")
        rows = [r for r in rows if dim in r["image_dimensions"]]
    group, cursor = page(rows, q, k)
    picks = []
    for r in group:
        require(r["video_sha256"] == digest, "catalog revision")
        # Do not expose native filesystem references. Keep independent raw opinions.
        picks.append(dict(id=str(r["source_frame"]), ordinal=r["source_frame"], pts=r["pts"],
                          selected=True, frame_id=r["frame_id"], nominations=r["nominations"],
                          observations=r["observations"]))
    return dict(candidates=picks, matched=len(rows), next_cursor=cursor)


class Measures:
    def __init__(self, source, digest, ew_root, folder, metrics, reuse):
        self.source, self.sha, self.ew_root = source, digest, ew_root
        self.folder, self.m, self.reuse = folder, metrics, reuse
        self.index = self.binding = self.routes = self.scan = None
        self.ew = None
        self.artifacts = {}

    def _bind(self):
        if self.ew is None:
            checkout(self.ew_root, EW, ["p1","evidenweft_runtime"])
            self.runtime = tree()
            import evidenweft_runtime as ew
            self.ew = ew
            # EW probes v:0. Reject ambiguous/rotated streams or stream remapping.
            meta = json.loads(subprocess.check_output([
                "ffprobe","-v","error","-protocol_whitelist","file","-select_streams","v",
                "-show_entries","stream=index:stream_side_data=rotation","-of","json",self.source]))
            stream, = meta["streams"]
            self.m["ew_stream_probes"] += 1
            require(stream["index"] == 0 and not any(s.get("rotation", 0)
                    for s in stream.get("side_data_list", [])), "unsupported stream")

    def _clock(self):
        if self.binding is None:
            info, rows = self.ew.probe_source(self.source)
            self.m["ew_binding_probes"] += 1
            require(info["sha256"] == self.sha and rows and
                    all(p["pts"] < q["pts"] for p,q in zip(rows,rows[1:])), "ambiguous clock")
            self.binding = info, rows
        return self.binding

    def _full(self, cid):
        if self.index is not None:
            self.m["full_hits"] += 1
            return self.index
        directory = self.folder / cid
        t0 = perf_counter_ns()
        doc = self.ew.index_full_source(self.source, directory, runtime_root=self.runtime,
                                        fps_mode="all_real_pts", frame_limit=0)
        pool = doc["pool"]
        require(doc["video_sha256"] == self.sha and not doc["disabled_dimensions"]
                and doc["sampled_frame_count"] == doc["source_frame_count"] == len(pool)
                and all(p["source_frame"] == i for i,p in enumerate(pool))
                and all(p["pts"] < q["pts"] for p,q in zip(pool,pool[1:])), "partial index")
        receipt = load(directory / "receipt.json")
        require(len(receipt["measurements"]) == len(pool), "incomplete measurement support")
        self.m.update(full_builds=1, full_frames=len(pool), full_ns=perf_counter_ns()-t0,
                      full_windows=doc["analysis_windows"], **receipt["counts"])
        self.index = directory, doc
        return self.index

    def _fine(self, req):
        from evidenweft_runtime.indexing import index_demand_source
        q = decode_query(req, {"bounds_pts","roi","cursor"})
        info, rows = self._clock()
        lo, hi = q["bounds_pts"]
        require(type(lo) is type(hi) is int and rows[0]["pts"] <= lo <= hi <= rows[-1]["pts"],
                "invalid PTS")
        roi = q.get("roi")
        require(roi is None or (type(roi) is list and len(roi)==4 and all(type(n) is int for n in roi)),
                "invalid XYWH")
        scope = self.ew.refine_amr_scope(str(self.source), [lo,hi], roi=roi,
                    scope_id=req["scope"], level="nested" if roi else "time", source_binding=self.binding)
        if not scope["candidate_pts"]:
            return dict(status="NOT_SAMPLED", candidates=[], scope_record=scope)
        if roi is None:
            # The 0.6 nominator does not accept the requested= parameter of
            # current EW demand indexing. Keep this explicit all-real-PTS
            # measurement and filter AFTER ranking, never change the algorithm.
            directory, doc = self._full(req["call_id"])
            support = [r["pts"] for r in doc["pool"]]
            require(doc["time_base"]==info["time_base"] and
                    support==[r["pts"] for r in rows], "incompatible clock")
            self.m["fine_support_frames"] += len(support)
            self.m["fine_output_frames"] += len(scope["candidate_pts"])
            self._bind_artifacts(req,directory)
            coverage = dict(requested_pts=[lo,hi],output_pts=scope["candidate_pts"],
                            support_pts=support,ranking_scope="whole_index_time_projection",
                            parity_with_demand_index=None)
            return dict(status="UNKNOWN",time_base=info["time_base"],level="time",
                        automatic_attachments=scope["automatic_attachments"],
                        receipt=dict(coverage=coverage), **nomination_page(
                            directory,q,req["limit"],self.sha,set(scope["candidate_pts"])))
        directory = self.folder / req["call_id"]
        # ROI-local D1-D3 are NOT the global-filtered channels. Do not downsample
        # the original 30s support windows to just the requested interval.
        dims = ("D1","D2","D3")
        receipt = index_demand_source(self.source, directory, runtime_root=self.runtime,
                 source_binding=self.binding, dimensions=dims, bounds_pts=[lo,hi], roi=roi,
                 ranking_scope="roi_local")
        cov = receipt["coverage"]
        require(cov["output_pts"] == scope["candidate_pts"], "scope changed")
        self.m["fine_support_frames"] += len(cov["support_pts"])
        self.m["fine_output_frames"] += len(cov["output_pts"])
        self._bind_artifacts(req, directory)
        return dict(status="UNKNOWN", time_base=info["time_base"], level=scope["level"],
                    automatic_attachments=scope["automatic_attachments"], receipt=receipt,
                    **nomination_page(directory, q, req["limit"], self.sha))

    def _bind_artifacts(self, req, folder):
        # Host-only, task-private, never send these files through the provider transport.
        self.artifacts[req["call_id"]] = (folder, dict(req))

    def _measure(self, req):
        name, cid, k = req["algorithm"], req["call_id"], req["limit"]
        if name == "fine":
            return self._fine(req)
        q = decode_query(req, {"full":{"cursor","dimension"}, "dacf":set(),
                               "relations":{"cursor","channel"}}[name])
        directory, doc = self._full(cid)
        self._bind_artifacts(req, directory)
        result = dict(status="UNKNOWN", time_base=doc["time_base"], stream=0,
                      full_frames=len(doc["pool"]), sampling=doc["sampling"])
        if name == "full":
            result.update(dimensions=self.ew.ALL_DIMENSIONS, nomination_counts=doc["nomination_counts"],
                          **nomination_page(directory, q, k, self.sha))
        elif name == "dacf":
            if self.scan is None:
                info, rows = self._clock()
                require(info["time_base"]==doc["time_base"] and
                        [r["pts"] for r in rows]==[r["pts"] for r in doc["pool"]], "clock disagreement")
                scan = self.ew.low_level_scan(self.source, info, rows)
                require(scan["raster_count"]==len(rows) and len(scan["edges"])==len(rows)-1,
                        "incomplete DACF raster set")
                (directory/"scan.json").write_text(json.dumps(scan, allow_nan=False))
                self.m["dacf_frames"] += len(rows)
                self.m["dacf_edges"] += len(scan["edges"])
                self.scan = scan
            else:
                self.m["dacf_hits"] += 1
            plan = self.ew.plan_dacf_gap(doc, self.scan)
            (directory/"gap.json").write_text(json.dumps(plan, allow_nan=False))
            # This is an interval proposal, not a nominated frame or a negative finding.
            result.update(candidates=[], plan=plan)
        else:
            if self.routes is None:
                record = self.ew.compute_relations(self.source, directory, runtime_root=self.runtime,
                        enabled=tuple(dict.fromkeys((*self.ew.RELATION_OPTIONS, "R1"))))
                require(record["raster_count"] == len(doc["pool"]) and
                        record["source_sha256"] == self.sha, "partial relations")
                self.m.update(relation_frames=record["raster_count"], relation_roots=record["unique_comparison_roots"],
                              evolution_records=record["evolution_records"])
                self.routes = record, load(directory/"routes.json")
            else:
                self.m["relation_hits"] += 1
            record, routes = self.routes
            channel = q.get("channel", "E")
            require(channel in routes["enabled"], "unsupported relation channel")
            if channel == "E":
                rows = routes["evolution"]
            elif channel == "spatial":
                rows = [v for group in routes["domains_by_pts"].values() for v in group]
            else:
                rows = [v for p,group in routes["per_pts"].items() for v in group
                        if v["channel"] == channel and int(p)==v["pts"][0]]
            subset, cursor = page(rows, q, k)
            result.update(candidates=[], channel=channel, records=subset, matched=len(rows),
                          next_cursor=cursor, receipt=record, coordinate_scope=routes["coordinate_scope"])
        return result

    def run(self, req):
        with external_lock:
            self._bind()
            import cv2
            threads = cv2.getNumThreads()
            try:
                return self._measure(req)
            finally:
                cv2.setNumThreads(threads)
                if not self.reuse:
                    self.index = self.binding = self.routes = self.scan = None
