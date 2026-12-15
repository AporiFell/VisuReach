"""QCSF-4 research harness; no network, model, credentials or production changes.

Each trial uses a fresh subprocess. Neither gold nor historical timing is given
to the provider. The published native bridge trace is not an online model.
"""
import argparse
from collections import deque
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
Q4 = HERE.parent
Q3 = Q4.parent / "aks-l-qcsf3"
REPO = Q4.parents[2]
sys.path.insert(0, str(Q4))
import engine
import adapters


PINS = {
    "apollo124": "448801e586d6de8625ce66479b0ea4058b0095f24d391617047bea9f3cadcaa7",
    "bunny298": "8edea1168bb3017786d0a4569bdbf443e72a1e6d08b5cc739414c3bd8ce554e2",
    "controlled128": "9284ee3f10217d7a6b1067ae8b0ba4d9909e1faf659b4265cf9e00c4fc50e244",
    "controlled256": "f70820de4828e62d798f53e44fcf28dd90bae9931342f6cf600c0982ff7f6562",
    "controlled96+32": "b032b68f7cbf0a00f31e1ae929674e8fbcd9e15e2af502b370f938020cd92c9c",
    "greenland_nasa": "bf88ccac872d6bcbaad62b09e5af5cf267ea79d3ef49c997c957dbaa15745f93"
}
TASKS = {f"T{i*4+j+1:02d}": (case, j) for i, case in enumerate(PINS) for j in range(4)}
NAMES = ("aks", "overview", "peaks", "events", "delta")
ARMS = ("A", "B", "C*", "D", "D+")
K = 4
BUDGET = engine.Budget(max_calls=5, max_candidates=20, max_parallel=5, max_picks=K)


def check(valid, why):
    if not valid:
        raise ValueError(why)


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def digest(x):
    return sha256(encode(x).encode()).hexdigest()


def pinned(case):
    blob = (Q3 / "raw" / (case + ".json")).read_bytes()
    check(sha256(blob).hexdigest() == PINS[case], "wrong Q3 input")
    r = json.loads(blob)
    check(r["case"] == case, "case mismatch")
    return r


def project(code):
    case, j = TASKS[code]
    data = pinned(case)
    r = {k: data[k] for k in adapters.FIELDS}
    req = r["request"]
    q = req["queries"][j]
    p = dict(question=q["text"], target=q["id"], support=len(r["measured"]),
             span=req["span"], time_base=req["time_base"],
             available=[x["id"] for x in req["queries"]])
    return r, p


def public_board():
    return {k: project(k)[1] for k in TASKS}


def fixed(code, arm):
    if arm in ("A", "B"):
        order = [NAMES[0 if arm == "A" else 1]]
    else:
        check(arm in ("D", "D+"), "not a fixed arm")
        offset = (int(code[1:]) - 1) % len(NAMES)
        order = NAMES[offset:] + NAMES[:offset]
    return [[arm == "D+", [[name, "Requested dimension not observed",
                            "Local proposals only"] for name in order]],
            "No independently reviewed observations at proposal time"]


def expand(wave, p):
    if isinstance(wave, str):
        return dict(stop="UNKNOWN", reason=wave)
    parallel, calls = wave
    out = []
    for c in calls:
        check(type(c) is list and len(c) in (3, 4), "invalid call")
        name, gap, expect = c[:3]
        q = c[3] if len(c) == 4 else p["target"]
        check(q in p["available"], "not an archived query")
        out.append(dict(algorithm=name, query=q, limit=K, gap=gap, expect=expect))
    return dict(parallel=parallel, calls=out)


def allocate(queues, maximum=K):
    """One new address per nonempty queue per pass. No ranking across algorithms."""
    todo = [deque(x) for x in queues]
    out = []
    while any(todo):
        for q in todo:
            while q and q[0] in out:
                q.popleft()
            if q:
                out.append(q.popleft())
                if len(out) == maximum:
                    return out
    return out


def bridge_view(history, p):
    return [dict(status=h["status"], algorithm=h["request"]["algorithm"], query=h["request"]["query"],
                 points=[[int(x["id"]), x["pts"]] for x in h["result"]["candidates"]
                         if x["id"] in h["eligible"]]) for h in history]


def trial(code, arm, aks_root, actions=None, partial=False, movie=None):
    r, p = project(code)
    req = r["request"]
    task = dict(task_id=code, source=req["sha256"], scope=digest({
        k: req[k] for k in ("sha256", "stream", "time_base", "span")
    }) + ":" + r["support_sha256"], **p)
    grant = {k: task[k] for k in ("task_id", "source", "scope")}

    def allowed(query):
        return (all(query.get(k) == v for k, v in grant.items()) and
                ("query" not in query or query["query"] in p["available"]))

    check(allowed(grant), "ungranted task")
    functions = adapters.archive(r, aks_root, **grant)
    check(set(functions) == set(NAMES), "registry mismatch")
    if arm == "C":
        result = engine.orchestrate(task, functions, None, budget=BUDGET, authorize=allowed)
        check(result["status"] == "BLOCKED" and result["reason"] == "no_provider"
              and result["metrics"]["calls"] == 0, "null provider was not blocked")
        return dict(status="BLOCKED", reason="no_provider", calls=0, task=code)
    if arm == "C*":
        check(type(actions) is list, "missing native actions")
        waves = actions
    else:
        waves = fixed(code, arm)
    if partial and (not waves or type(waves[-1]) is not str):
        waves = waves + ["Checkpoint only; wait for external decision"]
    check(waves and type(waves[-1]) is str and all(type(w) is list for w in waves[:-1]),
          "expected explicit terminal reason")
    queue = deque(expand(w, p) for w in waves)
    report = engine.orchestrate(task, functions, lambda view: queue.popleft(), budget=BUDGET,
                                authorize=allowed, parallel_safe=NAMES,
                                mode="trace_replay" if arm == "C*" else "fixed_control")
    check(report["status"] == "UNKNOWN" and report["reason"] == waves[-1] and not queue,
          "request denied or incomplete")
    history = report["view"]["history"]
    pool = {i: pts for i, pts, *_ in r["measured"]}
    for h in history:
        check(not h["error"] and not h["receipts"] and h["result"]["proposal_only"],
              "adapter failure or unverified evidence")
        for x in h["result"]["candidates"]:
            check(pool.get(x["ordinal"]) == x["pts"] and x["id"] == str(x["ordinal"]),
                  "unsupported or changed PTS")
    if partial:
        return bridge_view(history, p)
    queues = [[int(s) for s in h["eligible"]] for h in history]
    output = allocate(queues)
    check(len(output) <= K and set(output) <= pool.keys(), "ineligible picks")
    facts = None
    if movie is not None:
        check(code == "T13" and len(output) == K and __debug__, "unsupported MCP control")
        spec = importlib.util.spec_from_file_location("q3_mcp", Q3 / "mcp_regression.py")
        mcp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mcp)
        verify_start = time.perf_counter_ns()
        facts = mcp.run(REPO, movie, req, output)
        facts["wall_ns"] = time.perf_counter_ns() - verify_start
        check([(v["ordinal"], v["pts"]) for v in facts["verified"]] ==
              [(i, pool[i]) for i in output] and len(facts["rejected"]) == 4, "bad delivery")
    records = []
    for h in history:
        raw = dict(h["result"])
        raw.pop("metrics", None)
        records.append(dict(name=h["request"]["algorithm"], q=h["request"]["query"],
                            eligible=[int(i) for i in h["eligible"]], status=h["status"],
                            excluded=[int(i) for i in raw["excluded"]], raw_sha=digest(raw)))
    decision_log = [{k: v for k, v in x.items() if k != "wall_ns"} for x in report["decisions"]]
    result = dict(code=code, arm=arm, target=p["target"], calls=records, output=output,
                  pts=[pool[i] for i in output], status=report["status"],
                  decisions=decision_log, source=req["sha256"], support=r["support_sha256"],
                  proposed_rejections=[], alternatives=[q["hypothesis"] for q in req["queries"]])
    return dict(result=result, verified=facts, metrics=report["metrics"])


def read_plan(file):
    def unique(pairs):
        check(len(dict(pairs)) == len(pairs), "duplicate key")
        return dict(pairs)
    actions = json.loads(file.read_text(), object_pairs_hook=unique)
    check(actions.keys() == TASKS.keys(), "missing or unexpected task")
    return actions


def worker(packet):
    before = time.perf_counter_ns()
    arm, code = packet["arm"], packet["task"]
    video = Path(packet["movie"]) if packet.get("movie") else None
    res = trial(code, arm, Path(packet["aks"]), packet["actions"], movie=video)
    wall = time.perf_counter_ns() - before
    me, child = [resource.getrusage(k) for k in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    res["profile"] = dict(worker_ns=wall, self_hwm_kib=me.ru_maxrss,
                          child_hwm_kib=child.ru_maxrss, self_cpu_s=me.ru_utime + me.ru_stime,
                          child_cpu_s=child.ru_utime + child.ru_stime)
    print(encode(res))


def execute(code, arm, aks, actions, movie=None):
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="2", OMP_NUM_THREADS="2",
               PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    args = encode(dict(task=code, arm=arm, aks=str(aks), actions=actions,
                       movie=str(movie) if movie else None))
    t0 = time.perf_counter_ns()
    # Sum *reaped child* CPU for this worker (includes its descendants); RUSAGE
    # breakdowns are also recorded inside the worker. Never sum process RSS.
    def cpu():
        t = resource.getrusage(resource.RUSAGE_CHILDREN)
        return t.ru_utime + t.ru_stime
    cpu0 = cpu()
    payload = subprocess.check_output([sys.executable, "-B", str(Path(__file__).resolve()), "_worker"],
                                      env=env, input=args.encode(), timeout=400)
    wall, used = time.perf_counter_ns() - t0, cpu() - cpu0
    res = json.loads(payload)
    costs = res.pop("profile")
    costs.update(process_ns=wall, process_cpu_s=round(used, 6), bytes_from_worker=len(payload),
                 schedule_ns=res["metrics"]["schedule_ns"], decision_ns=res["metrics"]["provider_ns"],
                 engine_ns=res["metrics"]["elapsed_ns"])
    return res["result"], costs, res["verified"]


# Hash the exact initial and second checkpoint files emitted by the manual
# bridge (default json.dumps with indent=2 and trailing LF). Only one copy of
# the full trace is stored. Previews use canonical compact JSON without LF.
SEALS = [
    ("d7a887dd45e13a6ade1da7cf01e36b206e56d552e52604f35c94652bdd4953a8",
     "dc6f9045be9dc993d9ab057fba84630539c7838bc6cf3d04468bf0be036a492a"),
    ("fce1c05455d6392d1fd2c664911964854c58da1ca8a63274814cc0017c3cdf3e",
     "7cb59101b5dc9badb67d21237ecb43eb5cbc59778a7bcdc59670518c9647682c"),
]


def preview(aks, actions):
    return {k: trial(k, "C*", aks, actions[k], partial=True) for k in TASKS
            if not actions[k] or not isinstance(actions[k][-1], str)}


def checkpoints(aks, plan):
    for n, (plan_pin, preview_pin) in enumerate(SEALS, 1):
        actions = {k: v[:n] for k, v in plan.items()}
        encoded = (json.dumps(actions, indent=2) + "\n").encode()
        check(sha256(encoded).hexdigest() == plan_pin, "changed native decision prefix")
        check(digest(preview(aks, actions)) == preview_pin, "changed proposal views")


def observables(row):
    return {k: v for k, v in row.items() if k not in ("decisions", "arm")}


def matrix(aks, plan, repeats):
    checks = [trial(code, "C", aks) for code in TASKS]
    rows, times = {}, []
    for rep in range(repeats):
        work = [(code, arm) for code in TASKS for arm in ARMS]
        for code, arm in work[::1 if rep % 2 == 0 else -1]:
            result, timing, facts = execute(code, arm, aks, plan[code])
            check(facts is None, "archive is not a visual observation")
            k = code + "/" + arm
            if rep == 0:
                rows[k] = result
            else:
                check(rows[k] == result, "nondeterministic proposal replay")
            times.append(dict(key=k, rep=rep, **timing))
    for code in TASKS:
        check(observables(rows[code+"/D"]) == observables(rows[code+"/D+"]),
              "parallelism changed proposals")
    return rows, checks, times


def with_mcp(aks, plan, movie):
    code = "T13"  # first query of full controlled fixture, chosen before the replay
    facts = {}
    for arm in ARMS:
        result, timing, verification = execute(code, arm, aks, plan[code], movie)
        print("MCP", code, arm, round(timing["process_ns"]/1e9, 2), file=sys.stderr, flush=True)
        facts[arm] = dict(result_sha=digest(result), cost=timing, audit=verification)
    return facts


def parse():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cmd", choices=["prompt", "bridge", "seals", "matrix", "mcp", "_worker"])
    p.add_argument("--aks", type=Path)
    p.add_argument("--plan", type=Path, default=HERE / "native.json")
    p.add_argument("--out", type=Path)
    p.add_argument("--movie", type=Path)
    p.add_argument("--repeat", type=int, default=2)
    args = p.parse_args()
    if args.cmd == "_worker":
        worker(json.load(sys.stdin))
        return
    if args.cmd == "prompt":
        print(encode(public_board()))
        return
    if args.aks is None:
        p.error("supply --aks directory with the pinned selector")
    plan = read_plan(args.plan)
    if args.cmd == "bridge":
        print(encode(preview(args.aks, plan)))
        return
    checkpoints(args.aks, plan)
    if args.cmd == "seals":
        print("ok: native actions, first and second proposal views")
        return
    if args.out is None:
        p.error("supply a new output directory")
    args.out.mkdir(parents=True, exist_ok=True)

    def save(file, obj):
        with (args.out / file).open("x") as f:
            f.write(encode(obj) + "\n")

    if args.cmd == "matrix":
        check(args.repeat >= 2, "at least two replays for order reversal")
        rows, blocked, timings = matrix(args.aks, plan, args.repeat)
        save("rows.json", rows)
        save("blocked.json", blocked)
        save("costs.json", timings)
    else:
        if not args.movie:
            p.error("supply --movie for the controlled source")
        save("mcp.json", with_mcp(args.aks, plan, args.movie))


if __name__ == "__main__":
    parse()
