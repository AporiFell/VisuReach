"""QCSF-4 research scheduler. No implicit selector, model, decoder or authority.

Inputs, callbacks and returned snapshots are JSON values except for host configuration.
Run from this folder. See INTERFACE.md for the protocol and trust boundary.
"""
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import time


STATES = frozenset({"NOT_SAMPLED", "NOT_FOUND", "NOT_APPLICABLE",
                    "FOUND_NOT_SELECTED", "UNKNOWN", "OBSERVED"})


def _check(ok):
    if not ok:
        raise ValueError("invalid orchestration contract")


def _text(x):
    return type(x) is str and bool(x.strip())


def _positive(x):
    return type(x) is int and x > 0


def _encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _snapshot(value):
    # Never lend the internal log or live objects to an adapter or a decision callback.
    return json.loads(_encode(value))


def _hash(value):
    return sha256(_encode(value).encode()).hexdigest()


def _no_duplicates(pairs):
    obj = dict(pairs)
    _check(len(pairs) == len(obj))
    return obj


@dataclass(frozen=True)
class Budget:
    max_calls: int = 6
    max_candidates: int = 24      # sum of requested local nomination limits
    max_parallel: int = 2
    max_picks: int = 4           # cap on final picks AND total inspection attempts
    max_raw_bytes: int = 1048576  # maximum accepted canonical adapter reply per call
    max_work: int | None = None
    max_memory: int | None = None  # declared concurrent scratch bytes, NOT a process limit

    def __post_init__(self):
        _check(all(_positive(x) for x in (self.max_calls, self.max_candidates,
                                         self.max_parallel, self.max_picks, self.max_raw_bytes)))
        _check(all(x is None or _positive(x) for x in (self.max_work, self.max_memory)))


class JsonLinesProvider:
    """One JSON view out, one JSON decision in. The caller supplies the transport."""
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    def __call__(self, view):
        self.writer.write(_encode(view) + "\n")
        self.writer.flush()
        line = self.reader.readline()
        if not line:
            raise EOFError("provider disconnected")
        return json.loads(line, object_pairs_hook=_no_duplicates)


def _interpret(raw, req):
    """Eligibility is local to this one call. Never modify raw or a peer."""
    _check(type(raw) is dict and raw["status"] in STATES)
    for key in ("task_id", "source", "scope", "query", "algorithm", "call_id"):
        _check(key not in raw or raw[key] == req[key])
    binding = raw.get("binding", {})
    _check(type(binding) is dict)
    for key in ("task_id", "source", "scope", "query", "algorithm", "call_id", "limit"):
        _check(key not in binding or binding[key] == req[key])
    vetoes = raw.get("excluded", [])
    _check(type(vetoes) is list and all(map(_text, vetoes)))
    _check(not vetoes or _text(raw.get("local_reason")))
    _check(type(raw["candidates"]) is list)
    seen, excluded, eligible = set(), set(vetoes), []
    for c in raw["candidates"]:
        _check(type(c) is dict and _text(c["id"]) and c["id"] not in seen)
        _check(type(c["selected"]) is bool and type(c.get("excluded", False)) is bool)
        for key in ("source", "scope", "task_id", "algorithm", "call_id", "query"):
            _check(key not in c or c[key] == req[key])
        if "ordinal" in c or "pts" in c:
            _check(type(c["ordinal"]) is int and c["ordinal"] >= 0 and type(c["pts"]) is int)
        seen.add(c["id"])
        if c["selected"] and not c.get("excluded") and c["id"] not in excluded:
            eligible.append(c["id"])
    _check(sum(c["selected"] for c in raw["candidates"]) <= req["limit"])
    if raw["status"] in {"NOT_SAMPLED", "NOT_FOUND", "NOT_APPLICABLE"}:
        _check(not raw["candidates"])
    if raw["status"] == "FOUND_NOT_SELECTED":
        _check(not eligible)
    if raw["status"] == "OBSERVED":
        _check(bool(raw["candidates"]))
    return eligible


def _receipts(checker, req, candidate):
    # The separate trusted verifier, NOT the adapter or model, is the authority.
    rows = _snapshot(checker(_snapshot(req), _snapshot(candidate)))
    _check(type(rows) is list)
    seen = set()
    for row in rows:
        _check(type(row) is dict and _text(row["reference"]) and
               row["id"] == candidate["id"] and row["id"] not in seen)
        for key in ("task_id", "source", "scope", "call_id"):
            _check(row[key] == req[key])
        for key in ("query", "algorithm"):
            _check(key not in row or row[key] == req[key])
        for key in ("ordinal", "pts"):
            if key in candidate:
                _check(type(row[key]) is int and row[key] == candidate[key])
        seen.add(row["id"])
    return rows


def _refs(rows, allowed, cap):
    _check(type(rows) is list and len(rows) <= cap)
    seen = set()
    for r in rows:
        _check(type(r) is dict and r.keys() == {"call_id", "id"})
        key = (r["call_id"], r["id"])
        _check(key in allowed and key not in seen)
        seen.add(key)
    return rows


class _Denied(Exception):
    pass


def orchestrate(task, algorithms, provider, *, catalog=None, budget=Budget(), authorize=None,
                verify=None, parallel_safe=(), mode="external", costs=None):
    """Run one authorized task. A provider chooses calls; a host controls capabilities.

    No credential, frame or label should be placed in the public task/catalog. No default
    authorization. For an interactive caller pass JsonLinesProvider(input, output).
    """
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    task, catalog = _snapshot(task), _snapshot({} if catalog is None else catalog)
    algorithms, parallel_safe = dict(algorithms), frozenset(parallel_safe)
    costs = _snapshot({} if costs is None else costs)
    _check(type(task) is dict and all(_text(task.get(k)) for k in
                                     ("task_id", "source", "question", "scope")))
    _check(type(budget) is Budget and type(catalog) is dict and _text(mode))
    _check(all(_text(k) and callable(v) for k, v in algorithms.items()))
    _check(parallel_safe <= algorithms.keys())
    for name in algorithms:
        for key, cap in (("work", budget.max_work), ("memory", budget.max_memory)):
            if cap is not None or key in costs.get(name, {}):
                _check(_positive(costs[name][key]))
    history, decisions = [], []
    used = dict(calls=0, candidates=0, work=0, inspections=0)
    timers = dict(provider_ns=0, schedule_ns=0, verify_ns=0)
    base = {k: task[k] for k in ("source", "scope", "task_id")}

    def public():
        remaining = {"calls": budget.max_calls - used["calls"],
                     "candidates": budget.max_candidates - used["candidates"]}
        remaining["inspections"] = budget.max_picks - used["inspections"]
        if budget.max_work is not None:
            remaining["work"] = budget.max_work - used["work"]
        return dict(task=task, algorithms=list(algorithms), catalog=catalog, costs=costs,
                    remaining=remaining, budget=asdict(budget), history=history)

    def finish(status, reason, *, picks=(), evidence=(), redact=False):
        report = dict(status=status, reason=reason, mode=mode, picks=list(picks),
                      evidence=list(evidence), decisions=[] if redact else decisions,
                      view=None if redact else public(), metrics={**used, **timers})
        result = _snapshot(report)
        result["metrics"].update(elapsed_ns=time.perf_counter_ns() - start,
                                 process_cpu_ns=time.process_time_ns() - cpu)
        return result

    def guard(req):
        try:
            ok = authorize(_snapshot(req)) is True
        except Exception:
            ok = False
        if not ok:
            raise _Denied()

    def recheck():
        guard(base)
        for row in history:
            guard(row["request"])

    def run_one(req):
        guard(base)
        guard(req)
        t0 = time.perf_counter_ns()
        try:
            reply = _encode(algorithms[req["algorithm"]](_snapshot(req)))
            _check(len(reply.encode()) <= budget.max_raw_bytes)
            raw = json.loads(reply)
            eligible = _interpret(raw, req)
            error = None
        except Exception as exc:
            # An unavailable locator neither deletes peers nor proves absence.
            raw, eligible, error = {"status": "UNKNOWN", "candidates": []}, [], type(exc).__name__
        guard(req)
        guard(base)
        return dict(request=req, result=raw, eligible=eligible, error=error,
                    digest=_hash([req, raw]), elapsed_ns=time.perf_counter_ns() - t0)

    if provider is None:
        return finish("BLOCKED", "no_provider", redact=True)
    if not callable(authorize):
        return finish("BLOCKED", "no_authorization", redact=True)
    if not algorithms:
        return finish("BLOCKED", "no_callable_algorithms", redact=True)

    try:
        # Every round consumes a finite call/inspection slot or terminates.
        while True:
            recheck()
            t = time.perf_counter_ns()
            try:
                decision = _snapshot(provider(_snapshot(public())))
            except Exception as exc:
                timers["provider_ns"] += time.perf_counter_ns() - t
                recheck()
                return finish("BLOCKED", "provider_error:" + type(exc).__name__)
            timers["provider_ns"] += time.perf_counter_ns() - t
            recheck()
            _check(type(decision) is dict)
            available = {(r["request"]["call_id"], i) for r in history for i in r["eligible"]}
            if "inspect" in decision:
                _check(decision.keys() == {"inspect", "gap", "expect"})
                _check(_text(decision["gap"]) and _text(decision["expect"]))
                if verify is None:
                    return finish("BLOCKED", "no_verifier")
                _check(type(decision["inspect"]) is list and decision["inspect"])
                if used["inspections"] + len(decision["inspect"]) > budget.max_picks:
                    return finish("UNKNOWN", "inspection_budget_refused")
                refs = _refs(decision["inspect"], available, budget.max_picks)
                by_call = {row["request"]["call_id"]: row for row in history}
                batch = []
                for ref in refs:
                    row = by_call[ref["call_id"]]
                    _check(not any(r["id"] == ref["id"] for r in row["receipts"]))
                    candidate = next(c for c in row["result"]["candidates"] if c["id"] == ref["id"])
                    batch.append((row, candidate))
                t = time.perf_counter_ns()
                changes = []
                for row, candidate in batch:
                    req = row["request"]
                    guard(base)
                    guard(req)
                    used["inspections"] += 1  # charge even on missing/invalid verification
                    error = None
                    try:
                        receipts = _receipts(verify, req, candidate)
                    except Exception as exc:
                        receipts, error = [], type(exc).__name__
                    guard(req)
                    guard(base)
                    row["receipts"].extend(receipts)
                    if receipts:
                        row["status"] = "OBSERVED"
                    changes.append(dict(call_id=req["call_id"], id=candidate["id"],
                                        verified=bool(receipts), error=error))
                elapsed = time.perf_counter_ns() - t
                timers["verify_ns"] += elapsed
                decisions.append(dict(action=decision, change=changes, wall_ns=elapsed))
                continue

            if "stop" in decision:
                _check(decision.keys() <= {"stop", "reason", "evidence", "picks"})
                _check(decision["stop"] in {"OBSERVED", "UNKNOWN"} and _text(decision["reason"]))
                verified = {(v["call_id"], v["id"]) for r in history for v in r["receipts"]}
                picks = _refs(decision.get("picks", []), available, budget.max_picks)
                decisions.append(dict(action=decision, change="stop_requested"))
                if decision["stop"] == "UNKNOWN":
                    return finish("UNKNOWN", decision["reason"], picks=picks)
                try:
                    refs = _refs(decision.get("evidence", []), verified, budget.max_picks)
                    _check(bool(refs))
                    if "picks" in decision:
                        _check(all(r in picks for r in refs))
                except (TypeError, ValueError, KeyError):
                    return finish("UNKNOWN", "unverified_stop", picks=picks)
                return finish("OBSERVED", decision["reason"], picks=picks or refs, evidence=refs)

            _check(decision.keys() <= {"calls", "parallel"})
            calls, parallel = decision["calls"], decision.get("parallel", False)
            _check(type(calls) is list and calls and type(parallel) is bool)
            reqs, memory, work, seats = [], [], 0, 0
            for i, c in enumerate(calls, used["calls"] + 1):
                _check(type(c) is dict and c.keys() <= {"algorithm", "query", "scope",
                                                        "limit", "gap", "expect"})
                _check(all(_text(c[k]) for k in ("algorithm", "query", "gap", "expect")))
                _check(c["algorithm"] in algorithms and _positive(c["limit"]))
                _check(c.get("scope", base["scope"]) == base["scope"])
                reqs.append(dict(base, algorithm=c["algorithm"], query=c["query"],
                                 call_id="c" + str(i), limit=c["limit"]))
                cost = costs.get(c["algorithm"], {})
                memory.append(cost.get("memory", 0))
                work += cost.get("work", 0)
                seats += c["limit"]

            log = dict(action=decision, call_ids=[r["call_id"] for r in reqs])
            decisions.append(log)
            if (used["calls"] + len(reqs) > budget.max_calls or
                    used["candidates"] + seats > budget.max_candidates or
                    (budget.max_work is not None and used["work"] + work > budget.max_work) or
                    (budget.max_memory is not None and max(memory) > budget.max_memory)):
                log["change"] = "budget_refused"
                return finish("UNKNOWN", "budget_refused")

            for req in reqs:
                guard(req)
            used["calls"] += len(reqs)
            used["work"] += work
            used["candidates"] += seats
            concurrent = (parallel and 1 < len(reqs) <= budget.max_parallel
                          and all(r["algorithm"] in parallel_safe for r in reqs)
                          and (budget.max_memory is None or sum(memory) <= budget.max_memory))
            log["execution"] = "parallel" if concurrent else "serial"
            t = time.perf_counter_ns()
            if concurrent:
                with ThreadPoolExecutor(max_workers=len(reqs)) as pool:
                    batch = list(pool.map(run_one, reqs))  # preserve plan order, not arrival order
            else:
                batch = [run_one(r) for r in reqs]
            log["wall_ns"] = time.perf_counter_ns() - t
            timers["schedule_ns"] += log["wall_ns"]

            for row in batch:
                raw = row["result"]
                guard(row["request"])
                row["receipts"] = []
                row["status"] = raw["status"]
                if row["status"] in {"OBSERVED", "UNKNOWN"} and raw["candidates"]:
                    row["status"] = "UNKNOWN" if row["eligible"] else "FOUND_NOT_SELECTED"
                history.append(row)
            log["change"] = [dict(call_id=r["request"]["call_id"], status=r["status"],
                                  eligible=len(r["eligible"]), verified=len(r["receipts"]))
                             for r in batch]
    except _Denied:
        return finish("BLOCKED", "host_denied", redact=True)
    except (ValueError, TypeError, KeyError, AttributeError):
        return finish("UNKNOWN", "invalid_decision")


@dataclass(frozen=True)
class Binding:
    """Opaque exact versions supplied and revalidated by the trusted host."""
    task_id: str
    source: str
    scope: str
    grant_generation: str
    stream: int
    clock: str      # digest of ordinal/PTS sequence and rational time base
    decoder: str
    preprocess: str
    model: str

    def __post_init__(self):
        _check(type(self.stream) is int and self.stream >= 0)
        _check(all(_text(v) for k, v in asdict(self).items() if k != "stream"))


class Intermediates:
    """Optional host-side, task-private immutable payloads only. Not an evidence cache.

    check(binding, kind, address) must revalidate authority AND source/generation.
    Builders are trusted, non-reentrant, and read only the requested material.
    """
    def __init__(self, binding, check, capacity):
        _check(type(binding) is Binding and callable(check) and _positive(capacity))
        self._binding, self._check, self._cap = binding, check, capacity
        self._lock, self._closed = Lock(), False
        self._payload, self._pending = OrderedDict(), {}
        self._stats = dict(bytes=0, hits=0, builds=0, waits=0, evictions=0)

    def stats(self):
        with self._lock:
            return dict(self._stats)

    def close(self):
        with self._lock:
            self._closed = True
            self._payload.clear()
            self._stats["bytes"] = 0

    def _guard(self, key):
        try:
            ok = self._check(*key) is True
        except Exception:
            ok = False
        if not ok:
            self.close()
            raise PermissionError("stale or denied material")

    def _live(self):
        if self._closed:
            raise PermissionError("closed task")

    def get(self, binding, kind, address, build):
        _check(type(binding) is Binding and binding == self._binding)
        _check((kind == "clock" and address is None) or
               (kind in {"rgb", "visual"} and type(address) is tuple and len(address) == 2
                and all(type(n) is int for n in address) and address[0] >= 0))
        key = binding, kind, address
        self._guard(key)
        owner = False
        with self._lock:
            self._live()
            value = self._payload.get(key)
            if value is not None:
                self._payload.move_to_end(key)
                self._stats["hits"] += 1
            elif key in self._pending:
                future = self._pending[key]
                self._stats["waits"] += 1
            else:
                owner = True
                future = self._pending[key] = Future()
                self._stats["builds"] += 1
        if owner:
            try:
                value = build()
                _check(type(value) is bytes and value)
                self._guard(key)
                with self._lock:
                    self._live()
                    if len(value) <= self._cap:
                        while self._stats["bytes"] + len(value) > self._cap:
                            self._stats["bytes"] -= len(self._payload.popitem(last=False)[1])
                            self._stats["evictions"] += 1
                        self._payload[key] = value
                        self._stats["bytes"] += len(value)
                future.set_result(value)
            except BaseException as exc:
                future.set_exception(exc)
                raise
            finally:
                with self._lock:
                    del self._pending[key]
        elif value is None:
            value = future.result()
        self._guard(key)
        with self._lock:
            self._live()
            return value


def _interactive():
    """Public, repository-pinned proposal replay only. Never accepts user media or a grant."""
    import argparse
    import sys
    from pathlib import Path
    from adapters import RAW, archive
    from registry import catalog

    ap = argparse.ArgumentParser(description="JSON Lines provider bridge for public Q3 Apollo q0")
    ap.add_argument("--aks", type=Path, help="optional directory of the pinned upstream selector")
    args = ap.parse_args()

    raw = json.loads((RAW / "apollo124.json").read_text())
    req = raw["request"]
    scope = _hash([req["stream"], req["time_base"], req["span"], raw["support_sha256"]])
    grant = dict(task_id="public-apollo-q0", source=req["sha256"], scope=scope)
    queries = {q["id"]: q["text"] for q in req["queries"]}
    task = dict(grant, question=req["queries"][0]["text"], queries=queries)

    def public_only(r):
        return (all(r.get(k) == v for k, v in grant.items())
                and ("query" not in r or r["query"] in queries))

    algorithms = archive(raw, args.aks, **grant)  # adapter validates the projection hash
    result = orchestrate(task, algorithms, JsonLinesProvider(sys.stdin, sys.stdout),
                         catalog=catalog(algorithms), authorize=public_only,
                         parallel_safe=algorithms, mode="public_archive_jsonl")
    print(_encode(dict(final=result)))


if __name__ == "__main__":
    _interactive()
