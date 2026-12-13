"""Synthetic immutable objects only. No media readers, networking or models."""
from collections import OrderedDict
from fractions import Fraction
from hashlib import sha256, shake_256
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def digest(data):
    return sha256(data).hexdigest()


def token(value):
    return digest(encode(value))


def generate(value, length):
    return shake_256(encode([50105, value])).digest(length)


SIZE = dict(R=8192, D=512, S=1024, I=1024, K=2048, V=512, O=512,
            U=512, P=4096, A=256, L=256, T=512)
START = dict(session="A", epoch=1, allowed=True, active=True, revision=1,
             content=1, track=1, blocks=1, phase=0, offset=0, filter=32,
             halo=768, available=2048, decoder=1, language="multilingual",
             model=1, beam=1, parser=1, parent=True, mapped=True, complete=True)


def fixture(c):
    raw = generate(["container", c["content"]], SIZE["R"])
    root = dict(locator="fixture", revision=c["revision"], representation="mux1",
                sha=digest(raw))
    child = raw[128:1152]
    link = dict(parent=token(root) if c["parent"] else None, sha=digest(child),
                representation="caption1", byte_slice=[128, 1152])
    return root, link, raw, child


def decision(c, root, link):
    if not c["allowed"]:
        return "revoked"
    if not c["active"]:
        return "cancelled"
    if link["parent"] != token(root):
        return "unverified_parent"
    if not c["mapped"]:
        return "unknown_clock"
    if not c["complete"]:
        return "incomplete"
    if c["available"] < c["halo"]:
        return "missing_context"
    return "issued"


def axis(stream, rate, start, duration, offset=0):
    def seconds(pts):
        value = Fraction(pts + offset, rate)
        return [value.numerator, value.denominator]
    return dict(stream=stream, pts=start, duration=duration, time_base=[1, rate],
                offset_ticks=offset, span=[seconds(start), seconds(start + duration)],
                map="fixture1", guard_ticks=0)


def graph(c, root, link):
    # Only a transformation's own parameters and ordered parent IDs enter its recipe.
    video = axis(0, 90000, 540000, 3600)
    sub = axis(3, 1000, 5375, 1500)
    yield "R", [], root
    yield "D", ["R"], dict(probe=1, streams=[0, 1, 2, 3])
    yield "S", ["R", "D"], dict(child=link, clock=sub)
    yield "I", ["R", "D"], dict(index=1, clock=video)
    yield "K", ["I", "R"], dict(rgb=1, clock=video)
    yield "V", ["K"], dict(analysis=1)
    yield "O", ["K"], dict(ocr=1, region=[0, 0, 20, 10])
    yield "U", ["S"], dict(parser=c["parser"], encoding="utf8")
    for i in range(c["blocks"]):
        p, a, l, t = [name + str(i) for name in "PALT"]
        track = c["track"]
        pts = {1: 270000, 2: 252000}[track] + i * 24000
        clock = axis(track, 48000, pts, 24000, c["offset"])
        dep = [pts - c["halo"], pts + 24000 + c["halo"]]
        yield p, ["R", "D"], dict(clock=clock, epoch="continuous1", context=dep,
                                  decoder=c["decoder"], mix="mono", output="s16@16000",
                                  resampler="mock1", phase=c["phase"], filter=c["filter"])
        yield a, [p], dict(vad=1, sealed=True)
        yield l, [p, a], dict(lid=1, window="sealed")
        yield t, [p, a, l], dict(clock=clock, model=c["model"],
                                 model_sha=token(["mock", c["model"]]),
                                 language=c["language"], beam=c["beam"], temp=0,
                                 history="reset", engine="mock1")


class Store:
    """Single-process, single writer. No persistent bootstrap or implicit migration."""
    def __init__(self, path, limit):
        self.path, self.limit = Path(path), limit
        self.lru = OrderedDict()
        self.held = set()
        self.used = 0
        self.peak = 0
        self.totals = dict(admitted=0, evicted=0, purged=0, corrupt=0,
                           header_writes=0, payload_writes=0)

    def drop(self, key, reason):
        assert key not in self.held
        size, _, _ = self.lru.pop(key)
        (self.path / key).unlink()
        self.used -= size
        self.totals[reason] += size

    def purge(self, session):
        for k, (_, _, owner) in list(self.lru.items()):
            if owner == session:
                self.drop(k, "purged")

    def read(self, key, recipe):
        if key not in self.lru:
            return None
        data = (self.path / key).read_bytes()
        header, _, payload = data.partition(b'\n')
        if (len(data) != self.lru[key][0] or
                header != encode(dict(recipe=recipe, key=key, sha=digest(payload)))):
            self.drop(key, "corrupt")
            return None
        self.lru.move_to_end(key)
        return payload

    def admit(self, key, recipe, payload, owner):
        header = encode(dict(recipe=recipe, key=key, sha=digest(payload))) + b'\n'
        size = len(header) + len(payload)
        if size + sum(self.lru[k][0] for k in self.held) > self.limit:
            return False
        while size + self.used > self.limit:
            self.drop(next(k for k in self.lru if k not in self.held), "evicted")
        assert key not in self.lru
        with (self.path / key).open("xb") as f:
            f.write(header + payload)
        self.lru[key] = size, len(header), owner
        self.used += size
        self.peak = max(self.peak, self.used)
        self.totals["admitted"] += size
        self.totals["header_writes"] += len(header)
        self.totals["payload_writes"] += len(payload)
        return True

    def snapshot(self):
        assert self.used == sum(f.stat().st_size for f in self.path.iterdir())
        return dict(self.totals, retained=self.used, peak=self.peak,
                    header_retained=sum(x[1] for x in self.lru.values()),
                    files=len(self.lru))


def domain(c):
    return [c["session"], c["epoch"]]


def can_deliver(ticket, c, request, graph_id):
    root, link, _, _ = fixture(c)
    return (ticket.get("status") == decision(c, root, link) == "issued"
            and ticket["domain"] == domain(c) and ticket["subscriber"] == request
            and ticket["source"] == root and ticket["graph"] == graph_id)


def run(plan, arm, budget, path, catalogue):
    cache = Store(path, budget)
    c = START.copy()
    rows, tickets, denied = [], {}, []
    for event, patch, *_ in plan["trace"]:
        c.update(patch)
        root, link, raw, child = fixture(c)
        status = decision(c, root, link)
        if status == "revoked":
            cache.purge(c["session"])
        if event in ("revoke", "grant"):
            prior = tickets["warm"]
            accepted = can_deliver(prior, c, "warm", prior["graph"])
            assert not accepted
            denied.append([event, "warm", accepted])
        ticket = dict(status=status, subscriber=event, generation=len(rows)+1,
                      domain=domain(c), source=root, schema="synthetic5")
        ops, nodes = [], {}
        if status == "issued":
            work = list(graph(c, root, link))
            generation = token(work)
            for name, deps, params in work:
                recipe = dict(v=1, name=name, params=params,
                              parents=[nodes[d] for d in deps])
                variant = generation if arm == "coarse" and name not in "RDS" else None
                key = token([domain(c), recipe, variant])
                data = cache.read(key, recipe)
                hit = data is not None
                if not hit:
                    if name == "R":
                        data = raw
                    elif name == "S":
                        data = child
                    else:
                        data = generate([name, params, recipe["parents"]], SIZE[name[0]])
                    if arm != "full":
                        assert cache.admit(key, recipe, data, c["session"])
                record = dict(recipe=recipe, sha=digest(data))
                ref = token(record)
                catalogue[ref] = record
                nodes[name] = ref
                if arm != "full":
                    ops.append([name, key, hit, cache.lru[key][0]])
            ticket.update(graph=token(nodes), nodes=nodes, verified=True,
                          observations={"visual":"V", "ocr":"O", "caption":"U",
                                        "mock_audio":[k for k in nodes if k.startswith("T")]},
                          relation="unresolved", product_ref=None)
            assert can_deliver(ticket, c, event, token(nodes))
            if event == "repeat":
                accepted = can_deliver(tickets["first"], c, event, token(nodes))
                assert not accepted
                denied.append([event, "first", accepted])
            if event in ("model", "session", "same_bytes"):
                previous = tickets[{"model":"repeat", "session":"same_locator",
                                    "same_bytes":"beam"}[event]]
                accepted = can_deliver(previous, c, previous["subscriber"], token(nodes))
                assert not accepted
                denied.append([event, previous["subscriber"], accepted])
        tickets[event] = ticket
        rows.append(dict(ticket=token(ticket), ops=ops, retained=cache.used))
    hits = sum(op[2] for row in rows for op in row["ops"])
    total = sum(len(t.get("nodes", {})) for t in tickets.values())
    return dict(rows=rows, denied=denied, stats=dict(cache.snapshot(), hits=hits,
                                     recomputed=total-hits)), tickets


def boundaries(path):
    cache = Store(path, 1000)
    keys = {n: token(n) for n in "ABCD"}
    recipe = {"v": 1}
    data = generate("test", 256)

    def put(n):
        return cache.admit(keys[n], recipe, data, "A")

    assert put("A") and put("B")
    cache.held.add(keys["A"])
    assert put("C") and keys["B"] not in cache.lru
    cache.held.add(keys["C"])
    assert not put("D") and list(cache.lru) == [keys["A"], keys["C"]]
    cache.held.clear()
    assert put("D") and keys["A"] not in cache.lru
    assert cache.read(keys["D"], {"v": 2}) is None
    assert put("D")
    with (Path(path) / keys["D"]).open("r+b") as f:
        f.truncate(200)
    assert cache.read(keys["D"], recipe) is None
    assert put("D") and cache.read(keys["D"], recipe) == data
    return dict(cache.snapshot(), cases=["skip_held", "all_held_refused",
                 "release", "recipe_mismatch_rejected", "short_file_rebuilt"])


def main():
    if not __debug__:
        raise RuntimeError("Run without -O")
    source = Path(__file__).with_name("expected.json").read_bytes()
    plan = json.loads(source)
    assert plan["seed"] == 50105
    records = {}
    with TemporaryDirectory() as tmp:
        full, tickets = run(plan, "full", 0, tmp, records)
    result = dict(plan_sha=digest(source), records=records, tickets=tickets, full=full,
                  receipt_bytes=sum(len(encode(t)) for t in tickets.values()))
    for budget in plan["budgets"] + [24576]:
        for arm in ["coarse", "fine"]:
            with TemporaryDirectory() as tmp:
                run_data, issued = run(plan, arm, budget, tmp, records)
                assert issued == tickets
                result[f"{arm}-{budget}"] = run_data
    with TemporaryDirectory() as tmp:
        result["boundary"] = boundaries(tmp)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
