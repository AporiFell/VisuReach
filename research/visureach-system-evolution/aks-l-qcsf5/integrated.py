"""Drive explicitly enabled live adapters via Q4 actions; no network or model agency claims.

Default input is generated locally. To use another file, the *trusted operator*
must supply all of --media, --root and --sha for a single whole-file grant.
Use --jsonl for an external decision provider; --demo is a prescribed smoke path.
"""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from host import Runtime, Limits, q4, LiveMCP
from live_mcp import source_digest, require

ROLES = {
    "overview": "VisuReach original metadata overview. No semantic inference.",
    "delta": "Adjacent thumbnail RGB differences, not semantic detection.",
    "ew": "EvidenWeft pair and relation measurements; not a physical identity.",
    "amr": "AMR scoped temporal/ROI refinement addresses, not observations.",
    "prediloom": "Offline planner suggestions from declared goals, not automatically executed.",
    "qcsf": "Query-specific semantic field and nominations, not evidence.",
    "events": "Semantic event proposals; not independently verified events.",
    "aks": "Pinned AKS selector over measured semantic scores.",
}


def fixture(folder):
    path = folder / "source.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=128x96:rate=5:duration=2.4",
                    "-threads","1","-c:v","libx264","-pix_fmt","yuv420p","-video_track_timescale",
                    "1000",path], check=True)
    return path


def stamp(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def demonstration(names):
    """Fixed smoke sequence only. No use of the returned scores, labels or model."""
    actions = []
    queries = {key: '{"grid":8}' for key in names}
    queries["overview"] = "overview"
    queries["prediloom"] = '{"goals":["change","distance","scope"]}'
    for key in ("qcsf","events","aks"):
        queries[key] = '{"texts":["a color test pattern","a moving object"],"grid":8}'
    ref = {"call_id": "c1","id":"0"}
    # Inspect the original first and then add independent proposals.
    order = sorted(names, key=lambda key: (key!="overview",key!="prediloom",key))
    for name in order:
        actions.append(dict(calls=[dict(algorithm=name, query=queries[name], limit=4,
                         gap=ROLES[name], expect="Independent result; no cross-algorithm veto")]))
        if name == "overview":
            actions.append(dict(inspect=[ref], gap="Original not examined",expect="source receipt"))
            actions.append(dict(disclose=dict(images=[ref])))
    actions.append(dict(stop="UNKNOWN",reason="Smoke test only. No semantic review performed."))
    return actions


def execute(path, root, digest, args):
    start = time.perf_counter_ns()
    path, root = path.resolve(strict=True), root.resolve(strict=True)
    require(root.is_dir() and path.is_file() and path.is_relative_to(root), "not authorized")
    identity = stamp(path)
    require(source_digest(path)==digest and stamp(path)==identity, "source pin or stat mismatch")
    # Explicit, trusted local whole-file grant. Never generated from provider arguments.
    grant = dict(task_id="one-shot-q5", source=digest, scope="whole-asset:stream0:immutable:grant1")
    def authorize(req):
        return (all(req.get(k)==v for k,v in grant.items()) and path.resolve(strict=True)==path
                and stamp(path)==identity)
    selected = args.enable.split(",")
    require(len(set(selected))==len(selected) and set(selected)<=ROLES.keys(), "unknown or duplicate capability")
    with ExitStack() as stack:
        ops = {}
        costs = {}
        adapters = None
        if set(selected)-{"overview"}:
            from adapters import RuntimeAdapters
            adapters = stack.enter_context(RuntimeAdapters(path, grant, ew_root=args.ew,
                    pl_root=args.pl,weights=args.weights,aks_root=args.aks,grid=8,reuse=not args.cold))
            adapters.restrict(selected)
            ops.update(adapters.algorithms())
            costs.update(adapters.costs())
        live = None
        # Disabling overview does not disable the separately granted observation path.
        if not args.no_observer:
            live = stack.enter_context(LiveMCP(path, digest, root))
            ops["overview"] = live.overview
            # This reservation counts metadata slots, not internal cold-index pixel work.
            costs["overview"] = lambda r: dict(samples=r["limit"], features=0)
        require(set(selected)<=ops.keys(), "requested adapter unavailable")
        limits = Limits(calls=16, candidates=128, samples=256, features=256, observations=4,
                        context_bytes=1048576, context_images=2, parallel=2)
        task = dict(grant, question=args.question, observer=bool(live))
        runtime = Runtime(task, {k:ops[k] for k in selected}, authorize=authorize,
                          catalog={k:ROLES[k] for k in selected}, limits=limits,
                          costs=costs, verify=live.verify if live else None,
                          image=live.image if live else None)
        if args.jsonl:
            report = runtime.run(q4.JsonLinesProvider(sys.stdin,sys.stdout),mode="interactive")
            return {"closed":True}  # host audit is not a model-context side channel
        from host import trace
        report = runtime.run(trace(demonstration(selected)),mode="prescribed_smoke")
        require(report["status"]=="UNKNOWN" and report["reason"].startswith("Smoke test only"),
                "prescribed trajectory incomplete")
        rows = report["view"]["history"]
        require(len(rows)==len(selected) and not any(row["error"] for row in rows),
                "a requested live adapter could not execute")
        require(authorize(grant) and source_digest(path)==digest and authorize(grant),
                "source changed during task")
        calls = [dict(algorithm=row["request"]["algorithm"], status=row["status"],
                      nominations=[(c["ordinal"],c["pts"]) for c in row["result"]["candidates"]],
                      plan=row["result"].get("plan")) for row in rows]
        observed = [r for row in rows for r in row["receipts"]]
        if "overview" in selected:
            require(len(observed)==1 and observed[0]["ordinal"]==0 and
                    report["budgets"]["context"]["images"]==1, "lost original")
        result = dict(source=digest, mode=report["mode"], status=report["status"],
                      budgets=report["budgets"], calls=calls, address_count=len(report["addresses"]),
                      observed_rgb=[r["sha256_rgb"] for r in observed],
                      adapters=adapters.stats() if adapters else {}, live=live.stats() if live else {})
    result["host_ns"] = time.perf_counter_ns()-start
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--jsonl",action="store_true")
    mode.add_argument("--demo",action="store_true")
    p.add_argument("--enable",required=True,help="explicit comma-separated capability names")
    p.add_argument("--no-observer",action="store_true",help="no grant for MCP (including overview)")
    p.add_argument("--cold",action="store_true",help="disable adapter reuse for comparison")
    p.add_argument("--question",default="Explore this source without drawing semantic conclusions.")
    p.add_argument("--sha")
    for arg in ("ew", "pl", "weights", "aks", "media", "root"):
        p.add_argument("--"+arg,type=Path)
    args = p.parse_args()
    provided = args.sha is not None, args.media is not None, args.root is not None
    if any(provided) and not all(provided):
        p.error("supply all of --media --root --sha, or none")
    if all(provided) and args.demo:
        p.error("the demonstration is only for the known synthetic clip")
    if all(provided):
        result = execute(args.media,args.root,args.sha,args)
    else:
        with tempfile.TemporaryDirectory() as d:
            path = fixture(Path(d))
            result = execute(path,Path(d),source_digest(path),args)
    print(json.dumps(result,sort_keys=True,indent=None if args.jsonl else 2))


if __name__ == "__main__":
    main()
