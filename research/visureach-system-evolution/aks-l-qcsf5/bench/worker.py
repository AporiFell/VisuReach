"""One fresh process, one grant, one request trajectory; diagnostics only."""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns

from inputs_q5 import digest, ensure
from process_meter import wire
from protocol import CASES

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


def h(value):
    return sha256(wire(value)).hexdigest()


def run(packet):
    direct = Counter()

    def audit(event, args):
        if event == "subprocess.Popen":
            direct[Path(str(args[0])).name] += 1
    sys.addaudithook(audit)
    from host import LiveMCP, Limits, Runtime, trace
    from adapters import RuntimeAdapters

    key, switched = packet["case"], packet["reuse"]
    cfg, source = CASES[key], packet["description"]
    path = Path(packet["path"]).resolve(strict=True)
    ensure(cfg["source"] == source["name"] and digest(path) == source["source"],
           "input integrity")
    grant = dict(task_id="fixed-trajectory:" + key, source=source["source"],
                 scope="pinned-clip:grant-1:stream-0:tb-1-1000")
    task = dict(**grant, question="What information is available on this generated source?")
    actions = cfg["actions"] + [dict(stop="UNKNOWN", reason="no semantic judgment in fixed traces")]
    wanted = [call["algorithm"] for action in actions for call in action.get("calls", [])]
    limits = Limits(calls=len(wanted), candidates=sum(c["limit"] for w in actions for c in w.get("calls", [])), observations=1,
                    samples=1024, features=1024,
                    context_bytes=1 << 20, context_images=1, parallel=2)
    with ExitStack() as stack:
        options = {k: Path(v) for k, v in packet["roots"].items()}
        a = stack.enter_context(RuntimeAdapters(path, grant, reuse=switched, grid=16,
                                               capacity=cfg["capacity"], **options))
        functions = a.algorithms()
        # Targeted strictness control only. Single-threaded, no parallel QCSF
        # calls. Do not retain individual text hits across a changed batch.
        if cfg.get("text_policy") == "expire_on_group_change":
            qcsf = functions["qcsf"]
            previous = None

            def strict_group(req):
                nonlocal previous
                current = tuple(json.loads(req["query"])["texts"])
                if previous is not None and previous != current:
                    a.text.clear()
                previous = current
                return qcsf(req)

            functions["qcsf"] = strict_group
        costs = a.costs()
        verify = image = None
        if cfg["suite"] in ("mcp", "full"):
            m = stack.enter_context(LiveMCP(path, grant["source"], path.parent))
            functions["overview"] = m.overview
            costs["overview"] = dict(samples=source["frame_count"], features=0)
            verify, image = m.verify, m.image
        ensure(set(wanted) <= functions.keys(), "unavailable algorithm: " + str(set(wanted)-functions.keys()))
        configured = functions
        runtime = Runtime(task, configured, authorize=lambda req: all(req.get(k)==v for k,v in grant.items()),
                          verify=verify, limits=limits, parallel_safe=set(configured) & {"delta", "ew"},
                          costs=costs, image=image)
        report = runtime.run(trace(actions), mode="fixed_trajectory")
        counters = dict(a.stats())
        mcp_stats = m.stats() if cfg["suite"] in ("mcp", "full") else None
    ensure(digest(path) == grant["source"], "source changed")
    ensure(report["status"] == "UNKNOWN" and report["reason"] == actions[-1]["reason"],
           "incomplete trace: " + str(report["reason"]))
    history = report["view"]["history"]
    ensure([r["request"]["algorithm"] for r in history] == wanted,
           "missing or substituted algorithm")
    semantic = []
    addresses = []
    for r in history:
        raw = dict(r["result"])
        raw.pop("metrics", None)
        ensure(r["error"] is None and raw["status"] != "NOT_APPLICABLE",
               f"{r['request']['algorithm']}: {r['error']}, {raw['status']}")
        ids = [(c.get("ordinal"), c.get("pts")) for c in raw["candidates"] if "ordinal" in c]
        for i, p in ids:
            ensure(type(i) is int and 0 <= i < source["frame_count"] and
                   type(p) is int and p == i*1000//source["fps"], "wrong PTS/source ordinal")
        addresses.append(ids)
        semantic.append(dict(request=r["request"], raw=raw, status=r["status"], eligible=r["eligible"]))
    facts = [{k: r[k] for k in ("ordinal", "pts", "sha256_rgb", "time_base", "semantic_support")}
             for item in history for r in item["receipts"]]
    verified = sum(len(h["receipts"]) for h in history)
    if cfg["suite"] in ("mcp", "full"):
        ensure(verified == 1 and report["budgets"]["context"]["images"] == 1, "unverified original")
    else:
        ensure(verified == 0, "unrequested verification")
    tic = perf_counter_ns()
    json_bytes = len(wire(report))
    encode_ns = perf_counter_ns() - tic
    rounds = [d for d in report["decisions"] if "calls" in d["action"]]
    return dict(case=key, reuse=switched, source=source["source"],
                output_sha256=h(semantic), proposed=addresses,
                verified=verified, mcp=mcp_stats, facts=facts, calls=wanted, repeated_nominations=sum(map(len, addresses))-len(report["addresses"]),
                budget=report["budgets"], metrics=report["metrics"], stats=counters,
                starts_python_direct=dict(direct), wave_ns=[d["wall_ns"] for d in rounds],
                mode=[d["execution"] for d in rounds], audit_bytes=json_bytes, encode_ns=encode_ns)


if __name__ == "__main__":
    sys.stdout.buffer.write(wire(run(json.load(sys.stdin))))
