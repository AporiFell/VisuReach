"""QCSF-5 host. Trusted host audit output is not the decision provider's view."""
from base64 import b64encode
from dataclasses import asdict, dataclass
from importlib.util import module_from_spec, spec_from_file_location
import sys
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("_q4_engine", HERE.parent / "aks-l-qcsf4/engine.py")
q4 = module_from_spec(spec)
spec.loader.exec_module(q4)
from live_mcp import LiveMCP


@dataclass(frozen=True)
class Limits:
    calls: int = 16
    candidates: int = 256
    samples: int | None = None
    features: int | None = None
    observations: int = 8
    context_bytes: int = 262144
    context_images: int = 0
    parallel: int = 2

    def __post_init__(self):
        for key, value in asdict(self).items():
            if key in {"samples", "features"} and value is None:
                continue
            if type(value) is not int or value < (1 if key == "parallel" else 0):
                raise ValueError("invalid limit: " + key)


def trace(actions):
    """Replay an explicitly supplied trajectory. Never a substitute for an agent."""
    it = iter(q4._snapshot(actions))
    return lambda view: next(it)


def _usage(view, limits):
    for key, value in limits.items():
        if value is not None and view[key] > value:
            return False
    return True


def _unknown(reason):
    return dict(stop="UNKNOWN", reason=reason)


def _size(value):
    return len(q4._encode(value).encode("utf-8"))


def _addresses(rows):
    out = {}
    for row in rows:
        req = row["request"]
        for candidate in row["result"]["candidates"]:
            if "ordinal" not in candidate:
                continue  # a planner may emit a non-frame proposal
            key = (candidate["ordinal"], candidate["pts"])
            slot = out.setdefault(key, dict(ordinal=key[0], pts=key[1], nominations=[], verified=[]))
            slot["nominations"].append(dict(call_id=req["call_id"], algorithm=req["algorithm"],
                                             query=req["query"], id=candidate["id"],
                                             eligible=candidate["id"] in row["eligible"]))
        for receipt in row["receipts"]:
            if "ordinal" in receipt and "pts" in receipt:
                slot = out.get((receipt["ordinal"], receipt["pts"]))
                if slot:
                    slot["verified"].append(dict(call_id=req["call_id"], id=receipt["id"]))
    return list(out.values())


class Runtime:
    """One task and one provider session per instance.

    The task scope binds the stream/time base, revision, grant and clock snapshot.
    Costs are trusted upper bounds per discovery request; cache hits do not refund
    these reservations. Image payloads may only come from an independent verifier.
    """
    def __init__(self, task, algorithms, *, authorize, verify=None, limits=Limits(), costs=None,
                 parallel_safe=(), catalog=None, image=None):
        self.task, self.algorithms = q4._snapshot(task), dict(algorithms)
        self.authorize, self.verify, self.image = authorize, verify, image
        self.limits = limits
        self.costs = {} if costs is None else dict(costs)
        self.catalog = {} if catalog is None else q4._snapshot(catalog)
        self.parallel_safe = tuple(parallel_safe)
        self._spent = {"samples": 0, "features": 0}
        self._missing = set()
        self._ctx = {"bytes": 0, "images": 0, "views": 0}
        self._disclosures = []
        self._used = False

    def _project(self, view, disclose):
        # Bound complete serialized decision views (including repeated history).
        history = view["history"]
        remaining = self.limits.context_bytes - self._ctx["bytes"]
        obj = {k: view[k] for k in ("task", "algorithms", "catalog", "remaining")}
        obj.update(history=[], omitted=len(history), images=[],
                   context_before=dict(bytes=remaining, images=self.limits.context_images-self._ctx["images"]))
        obj["remaining"].update({k: None if getattr(self.limits, k) is None else
                                  getattr(self.limits, k)-v for k, v in self._spent.items()})
        for name, key in (("calls", "calls"), ("candidates", "candidates"), ("observations", "inspections")):
            if not getattr(self.limits, name):
                obj["remaining"][key] = 0
        if disclose is not None:
            if type(disclose) is not dict or set(disclose)-{"images", "details"}:
                return None
            selected = disclose.get("images", [])
            details = disclose.get("details", [])
            if (type(selected) is not list or type(details) is not list or not (selected or details)
                    or len(selected) > obj["context_before"]["images"]):
                return None
            checked = {(r["call_id"], r["id"]): r for h in history for r in h["receipts"]}
            if selected and self.image is None:
                return None
            for ref in selected:
                if type(ref) is not dict or set(ref) != {"id", "call_id"}:
                    return None
                receipt = checked.get((ref["call_id"], ref["id"]))
                if receipt is None:
                    return None
                data = self.image(q4._snapshot(receipt))
                if type(data) is not bytes or not data or len(data) > remaining:
                    return None
                obj["images"].append(dict(ref=ref, png=b64encode(data).decode("ascii")))
            detail_index = {h["request"]["call_id"]: h for h in history}
            if len(set(details)) != len(details) or any(i not in detail_index for i in details):
                return None
            # Adapters must expose public data only (never paths, tokens or grants).
            for cid in details:
                h = detail_index[cid]
                obj["history"].append({k:h[k] for k in ("request", "result", "status", "eligible", "error")})
            obj["omitted"] -= len(details)
        else:
            for h in reversed(history):
                req = h["request"]
                visible = dict(call_id=req["call_id"], algorithm=req["algorithm"], query=req["query"],
                               status=h["status"], error=h["error"], eligible=h["eligible"],
                               observed=[receipt["id"] for receipt in h["receipts"]])
                obj["history"].insert(0, visible)
                obj["omitted"] -= 1
                if _size(obj) > remaining:
                    obj["history"].pop(0)
                    obj["omitted"] += 1
                    break
        size = _size(obj)
        if size > remaining:
            return None
        self._ctx["bytes"] += size
        self._ctx["images"] += len(obj["images"])
        self._ctx["views"] += 1
        self._disclosures.append(dict(bytes=size, images=len(obj["images"]), omitted=obj["omitted"],
                                      requested=disclose, digest=q4._hash(obj)))
        return obj

    def _reservations(self, calls, count):
        delta = {"samples": 0, "features": 0}
        missing = set()
        for i, call in enumerate(calls, count + 1):
            if call["algorithm"] not in self.algorithms or not q4._positive(call["limit"]):
                raise ValueError("invalid request")
            req = {k: self.task[k] for k in ("source","scope","task_id")}
            req.update(call_id=f"c{i}", algorithm=call["algorithm"], query=call["query"], limit=call["limit"])
            row = self.costs.get(call["algorithm"], {})
            if callable(row):
                row = row(req)
            for key in delta:
                value = row.get(key)
                if value is None and getattr(self.limits, key) is None:
                    missing.add(key)
                elif type(value) is not int or value < 0:
                    raise ValueError("unknown or invalid discovery reservation")
                else:
                    delta[key] += value
        after = {k: self._spent[k] + amount for k,amount in delta.items()}
        if not _usage(after, {k:getattr(self.limits,k) for k in delta}):
            return False
        self._spent = after
        self._missing.update(missing)
        return True

    def run(self, provider, *, mode="explicit"):
        if self._used:
            raise RuntimeError("use a fresh Runtime for a new task")
        self._used = True
        started = time.perf_counter_ns()
        cfg = self.limits
        budget = q4.Budget(max_calls=max(1,cfg.calls), max_candidates=max(1,cfg.candidates),
                           max_parallel=cfg.parallel, max_picks=max(1,cfg.observations))

        def step(view):
            more = None
            while True:
                projected = self._project(view, more)
                if projected is None:
                    return _unknown("context_budget_or_reference_refused")
                decision = q4._snapshot(provider(q4._snapshot(projected)))
                if type(decision) is not dict or set(decision) != {"disclose"}:
                    break
                more = decision["disclose"]
                # No intermediate repeated callback after a grant expires.
                base = {k:self.task[k] for k in ("task_id","source","scope")}
                if (type(more) is not dict or self.authorize(base) is not True or
                        any(self.authorize(q4._snapshot(h["request"])) is not True for h in view["history"])):
                    return _unknown("disclosure_denied")
            if type(decision) is not dict:
                return decision
            if "calls" in decision:
                calls = decision["calls"]
                try:
                    if (not cfg.calls or not cfg.candidates or len(calls) > view["remaining"]["calls"]
                            or sum(c["limit"] for c in calls) > view["remaining"]["candidates"]
                            or not self._reservations(calls, len(view["history"]))):
                        return _unknown("discovery_budget_refused")
                except (KeyError, ValueError, TypeError, AttributeError):
                    return _unknown("invalid_discovery_reservation")
            if "inspect" in decision and not cfg.observations:
                return _unknown("observation_budget_refused")
            return decision

        report = q4.orchestrate(self.task, self.algorithms, step if provider is not None else None,
                                catalog=self.catalog, budget=budget, verify=self.verify,
                                parallel_safe=self.parallel_safe, mode=mode, authorize=self.authorize)
        metrics = report["metrics"]
        report["budgets"] = dict(limits=asdict(cfg),
            discovery=dict(calls=metrics["calls"], candidates=metrics["candidates"],
                           **{k: None if k in self._missing else v for k,v in self._spent.items()}),
            observation=dict(attempts=metrics["inspections"]), context=dict(self._ctx))
        view = report["view"]
        report["addresses"] = _addresses(view["history"]) if view else []
        report["disclosures"] = self._disclosures if view else []
        metrics["runtime_ns"] = time.perf_counter_ns() - started
        return report


def smoke(media, interactive=False):
    """Fresh synthetic source, no external media path or credentials in this demo."""
    from live_mcp import source_digest
    video = media/"demo.mp4"
    import subprocess
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=128x96:rate=5:duration=2.4",
                    "-threads","1","-c:v","libx264","-pix_fmt","yuv420p","-video_track_timescale",
                    "1000",video], check=True)
    grant = dict(task_id="q5-public-smoke",source=source_digest(video),
                 scope="generated-whole-clip:stream0:1/1000:grant1")
    goal = "Find an initial direct observation, then retain it while expanding the candidate list"
    with LiveMCP(video, grant["source"], media) as live:
        allowed = lambda req: all(req.get(k)==v for k,v in grant.items())
        names = {"overview":live.overview}
        rt = Runtime(dict(grant,question=goal), names, authorize=allowed, verify=live.verify,
                     image=live.image, limits=Limits(calls=3,candidates=18,observations=2,
                                                    context_images=1,context_bytes=262144))
        if interactive:
            return rt.run(q4.JsonLinesProvider(sys.stdin,sys.stdout),mode="interactive")
        initial = dict(call_id="c1",id="0")
        actions = [
            dict(calls=[dict(algorithm="overview",query="full",limit=4,
                             gap="no addresses",expect="catalog metadata")]),
            dict(inspect=[initial],gap="no originals",expect="first source receipt"),
            dict(disclose=dict(images=[initial])),
            dict(calls=[dict(algorithm="overview",query="full",limit=6,
                             gap="unseen intervals",expect="more addresses without replacing the first")]),
            dict(stop="OBSERVED",reason="Only the original at position zero is observed. No semantic claim.",
                 evidence=[initial]),
        ]
        report = rt.run(trace(actions),mode="prescribed_smoke")
        if report["status"] != "OBSERVED":
            raise ValueError("original observation smoke failed: "+report["reason"])
        # Independent byte comparison is a regression control, not an extra provider observation.
        row = report["view"]["history"][0]
        receipt, = row["receipts"]
        original = subprocess.check_output(["ffmpeg","-v","error","-i",video,"-frames:v","1",
                                            "-pix_fmt","rgb24","-f","rawvideo","-"])
        from hashlib import sha256
        if (sha256(original).hexdigest()!=receipt["sha256_rgb"] or receipt["ordinal"]!=0
                or receipt["pts"]!=0 or receipt["time_base"]!="1/1000"):
            raise ValueError("independent original regression mismatch")
        slot = next(a for a in report["addresses"] if a["ordinal"]==0)
        if (slot["verified"]!=[initial] or len(slot["nominations"])!=2
                or not report["budgets"]["context"]["images"]==1):
            raise ValueError("unexpected observation loss")
        return dict(mode=report["mode"],status=report["status"], verified_rgb=receipt["sha256_rgb"],
                    semantic_support=receipt["semantic_support"], repeated_address=slot,
                    counts=live.stats(),budgets=report["budgets"],source=grant["source"])


if __name__ == "__main__":
    import argparse
    import tempfile
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke",action="store_true",help="run the prescribed synthetic MCP regression")
    mode.add_argument("--jsonl",action="store_true",help="drive the same synthetic source interactively")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as d:
        result = smoke(Path(d), interactive=args.jsonl)
        if args.jsonl:
            # The full host report is private. Do not bypass the context gate on exit.
            print(q4._encode({"closed":True}))
        else:
            print(json.dumps(result,sort_keys=True,indent=2))
