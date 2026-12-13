"""Independent table/LRU and synthetic receipt accounting. Does not import study."""
import json
import sys
from fractions import Fraction
from hashlib import sha256, shake_256
from pathlib import Path


def packed(obj):
    return json.dumps(obj, separators=(',', ':'), sort_keys=True).encode()


def ident(obj):
    return sha256(packed(obj)).hexdigest()


base = Path(__file__).resolve().parent
source = (base / "expected.json").read_bytes()
plan = json.loads(source)
out = json.loads((Path(sys.argv[1]) if len(sys.argv) > 1 else base / "receipts.json").read_bytes())
if not __debug__:
    raise RuntimeError("Run without -O")
assert sha256(source).hexdigest() == out["plan_sha"]
sizes = dict(zip("RDSIKVOUPALT", [8192,512,1024,1024,2048,512,512,512,4096,256,256,512]))
table = plan["groups"]
records = out["records"]
tickets = out["tickets"]
assert len(tickets) == len(plan["trace"])
assert sum(len(packed(t)) for t in tickets.values()) == out["receipt_bytes"]


def expand(groups):
    return [node for g in groups.split() for node in table.get(g, g).split()]


def validate(t, c, order, changed, prev):
    ids = t["nodes"]
    assert t["verified"] and t["graph"] == ident(ids) and set(ids) == set(order)
    assert t["product_ref"] is None and t["relation"] == "unresolved"
    assert t["observations"] == dict(visual="V", ocr="O", caption="U",
                                     mock_audio=[f"T{i}" for i in range(c["blocks"])])
    raw = shake_256(packed([50105, ["container", c["content"]]])).digest(8192)
    assert t["source"]["sha"] == sha256(raw).hexdigest()
    assert t["source"]["revision"] == c["revision"]
    edges = dict(R=[], D=["R"], S=["R","D"], I=["R","D"], K=["I","R"],
                 O=["K"], V=["K"], U=["S"])
    for i in range(c["blocks"]):
        p, a, l, x = (n+str(i) for n in "PALT")
        edges.update({p:["R","D"], a:[p], l:[p,a], x:[p,a,l]})
    for name, ref in ids.items():
        rec = records[ref]
        r = rec["recipe"]
        params = r["params"]
        assert ref == ident(rec) and name == r["name"] and r["v"] == 1
        assert r["parents"] == [ids[k] for k in edges[name]]
        if name == "R":
            data = raw
            assert params == t["source"]
        elif name == "S":
            data = raw[128:1152]
            assert params["child"]["parent"] == ident(t["source"])
            assert params["child"]["sha"] == rec["sha"]
        else:
            data = shake_256(packed([50105, [name, params, r["parents"]]])).digest(sizes[name[0]])
        assert sha256(data).hexdigest() == rec["sha"]
        if name == "U":
            assert params["parser"] == c["parser"]
        if name[0] in "PT":
            start = (270000 if c["track"] == 1 else 252000) + int(name[1])*24000
            if name[0] == "P":
                assert params["context"] == [start-c["halo"], start+24000+c["halo"]]
                assert [params[k] for k in ("phase","decoder","filter")] == [c[k] for k in ("phase","decoder","filter")]
            else:
                assert params["model_sha"] == ident(["mock", c["model"]])
                assert all(params[k] == c[k] for k in ("model", "language", "beam"))
            exp = (c["track"], start, 48000, 24000, c["offset"])
        elif name in ["K", "I"]:
            exp = (0, 540000, 90000, 3600, 0)
        elif name == "S":
            exp = (3, 5375, 1000, 1500, 0)
        else:
            continue
        axis = params["clock"]
        stream, pts, rate, length, delta = exp
        assert [axis[k] for k in ["stream","pts","time_base","duration","offset_ticks"]] == [
            stream, pts, [1,rate], length, delta]
        assert [Fraction(*v) for v in axis["span"]] == [
            Fraction(pts+delta,rate), Fraction(pts+delta+length,rate)]
    if changed:
        assert set(changed) == {n for n in order if ids[n] != prev.get(n)}


c = dict(blocks=1, track=1, revision=1, content=1, offset=0, phase=0, filter=32,
         decoder=1, model=1, parser=1, beam=1, language="multilingual", halo=768,
         session="A", epoch=1)
orders = []
prev = {}
seen = set()
for idx, (event, patch, status, fine, coarse) in enumerate(plan["trace"]):
    c.update(patch)
    ticket = tickets[event]
    assert ticket["subscriber"] == event and ticket["status"] == status
    assert ticket["generation"] == idx+1 and ticket["domain"] == [c["session"],c["epoch"]]
    order = []
    if status == "issued":
        order = expand("base more" if c["blocks"] == 2 else "base")
        change = expand(fine) if event not in ("session","grant") else []
        validate(ticket, c, order, change, prev)
        if not change:
            assert prev == ticket["nodes"]
        prev = ticket["nodes"]
        seen.update(prev.values())
    else:
        assert set(ticket) == {"domain","generation","schema","source","status","subscriber"}
    orders.append(order)
    assert out["full"]["rows"][idx] == dict(ops=[], ticket=ident(ticket), retained=0)
assert seen == set(records)
total = sum(map(len,orders))
assert out["full"]["stats"]["recomputed"] == total
print("full", total, "records", len(records), "receipt bytes", out["receipt_bytes"])


def check(arm, cap):
    results = out[f"{arm}-{cap}"]
    # Virtual keys are (name, row of last declared change). Never derive a cache key.
    active, actual, resident, owners = {}, {}, {}, {}
    first = hits = peak = admitted = evicted = purged = headers = 0
    assert len(results["rows"]) == len(orders)
    for i, (event, _, status, fine, coarse) in enumerate(plan["trace"]):
        ticket = tickets[event]
        row = results["rows"][i]
        assert row["ticket"] == ident(ticket)
        if status == "revoked":
            for k in list(resident):
                if owners[k] == ticket["domain"][0]:
                    purged += resident.pop(k)[0]
        fresh = expand(fine if arm == "fine" else coarse)
        assert set(fresh) <= set(orders[i])
        first += len(fresh)
        assert [op[0] for op in row["ops"]] == orders[i]
        for name, key, hit, size in row["ops"]:
            if name in fresh:
                active[name] = name, i
            virtual = active[name]
            if virtual not in actual:
                assert key not in actual.values()
                actual[virtual] = key
            assert actual[virtual] == key and hit == (virtual in resident)
            record = records[ticket["nodes"][name]]
            header = len(packed(dict(record, key=key)))+1
            assert size == header + sizes[name[0]]
            if hit:
                hits += 1
                assert resident.pop(virtual) == (size,header)
            else:
                while size + sum(v[0] for v in resident.values()) > cap:
                    evicted += resident.pop(next(iter(resident)))[0]
                admitted += size
                headers += header
            owners[virtual] = ticket["domain"][0]
            resident[virtual] = size,header
            peak = max(peak, sum(v[0] for v in resident.values()))
        assert row["retained"] == sum(v[0] for v in resident.values())
    expected = dict(hits=hits, recomputed=total-hits, peak=peak, admitted=admitted,
                    purged=purged, evicted=evicted, retained=admitted-purged-evicted,
                    files=len(resident), header_writes=headers, payload_writes=admitted-headers,
                    header_retained=sum(v[1] for v in resident.values()), corrupt=0)
    assert peak <= cap and expected == results["stats"]
    if cap == max(plan["budgets"]):
        assert evicted == 0 and total-hits == first
    print(arm, cap, "first", first, "capacity", total-hits-first, expected)
    return total-hits


for arm, data in out.items():
    if arm == "full" or arm.startswith(("coarse-", "fine-")):
        assert data["denied"] == [
            ["repeat", "first", False], ["model", "repeat", False],
            ["same_bytes", "beam", False], ["session", "same_locator", False],
            ["revoke", "warm", False], ["grant", "warm", False]]
for cap in plan["budgets"] + [24576]:
    coarse = check("coarse", cap)
    fine = check("fine", cap)
    print("fewer computations", fine < coarse)
b = out["boundary"]
assert b["files"] == 2 and b["peak"] <= 1000 and b["corrupt"] == b["retained"]
assert b["admitted"] == b["evicted"]+b["corrupt"]+b["retained"]
print("receipt, identity, clock, table, LRU and accounting checks passed")
