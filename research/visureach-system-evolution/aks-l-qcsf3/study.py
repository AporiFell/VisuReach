"""Run fixed-support counterfactuals from measured receipts. Standard library only."""
from itertools import permutations
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns, process_time_ns

from scope import (authorize_record, propose, select, counterfactual, check, encode, digest)

ROOT = Path(__file__).resolve().parent
MODES = ("union", "local", "soft", "protect", "marginal")


def labels_of(r):
    by_id = {}
    for q, a, b, l, h in r["labels"]:
        check(a < b and l <= h and all(q != oq or b <= x or y <= a
                                       for oq, x, y, _, _ in by_id.values()), "ambiguous labels")
        by_id[f"{q}:{a}-{b}"] = (q, a, b, l, h)
    return by_id


def hit(labels, picks):
    return {name for name, (q, a, b, _, _) in labels.items()
            if any(a <= i < b for i in picks.get(q, ()))}


def evaluate(labels, picks, support, k, scale, refs):
    for order in picks.values():
        check(len(order) == len(set(order)) == k and set(order) <= support.keys(), "unequal K/support")
    dims = sorted({v[0] for v in labels.values()})
    short = {name for name, (_, _, _, l, h) in labels.items() if (h-l)*scale <= 2}
    num = {name: sum(a <= i < b for i in picks[q]) for name, (q, a, b, _, _) in labels.items()}
    hits = hit(labels, picks)
    per_dim = {q: [sum(x[0] == q and n in hits for n, x in labels.items()),
                   sum(x[0] == q for x in labels.values())] for q in dims}
    delta = [min(max(l-support[i], support[i]-h, 0)*scale for i in picks[q])
             for q, _, _, l, h in labels.values()]
    gains = []
    previous = set()
    for j in range(1, k+1):
        covered = hit(labels, {q: order[:j] for q, order in picks.items()})
        gains.append(len(covered-previous))
        previous = covered
    total = k*len(dims)
    return dict(picks=picks, hit=sorted(hits), recall=[len(hits), len(labels)],
                short=[len(hits & short), len(short)], per_dimension=per_dim,
                repeated=[sum(num.values())-len(hits), total], bracket=[sum(num.values()), total],
                nearest_s=round(sum(delta)/len(labels), 5), marginal_hits_by_slot=gains,
                budget_efficiency=[len(hits), k*len(picks)], allocated=k*len(picks),
                vs={x: dict(gained=sorted(hits-z), lost=sorted(z-hits),
                            net_gain=len(hits)-len(z)) for x, z in refs.items()})


def nomination_grid(base, names, labels):
    """Only two X/Y origin rows at a time. Y loses address i if X's mask is globalized."""
    output = {}
    for x, y in permutations(names, 2):
        damage, local_loss = {}, 0
        before, after = {}, {}
        for q, votes in base.items():
            vx, vy = votes[x], votes[y]
            before[q] = list(vy.order)
            # Filter each origin before merging. Measure address loss in Y’s own
            # still accessible queue, not slots it may later lose to budget.
            local = [i for i in vy.order if i not in vy.exclude]
            local_loss += len(set(before[q]) - set(local))
            damage[q] = [i for i in vy.order if i in vx.exclude]
            after[q] = [i for i in vy.order if i not in vx.exclude]
            check(not set(vx.order) & vx.exclude, "self loss in original providers")
        n = sum(map(len, damage.values()))
        cap = sum(map(len, before.values()))
        original, surviving = hit(labels, before), hit(labels, after)
        output[x+"->"+y] = dict(removed_from_Y=damage,
            lost_candidate_rate=[n, cap], lost_Y_hits_no_refill=sorted(original-surviving),
            impact=[len(original-surviving), len(original)], local_lost=[local_loss, cap])
    return output


def build(r, k):
    hidden = {key: r[key] for key in ("request", "result", "measured", "fusion", "support_sha256")}
    qs = [x["id"] for x in r["request"]["queries"]]
    panels, votes, arms = {}, {}, {}
    names = ("A", "B", "C")
    for q in qs:
        panel = authorize_record(hidden, q, k)
        votes[q] = {x: propose(panel, hidden, x) for x in names}
        panels[q] = panel
    for partner in ("B", "C"):
        pair = {q: panels[q].add(v["A"]).add(v[partner]) for q, v in votes.items()}
        arms[partner] = {mode: {q: select(p, mode) for q, p in pair.items()}
                         for mode in ("A", partner, *MODES)}
        for x in ("A", partner):
            arms[partner]["unsafe_"+x] = {q: counterfactual(p, x) for q, p in pair.items()}
    # Exploratory sensitivity: swap registration order; no best-of-two selection.
    reverse = {q: panels[q].add(v["B"]).add(v["A"]) for q, v in votes.items()}
    sensitivity = {m: {q: select(p, m) for q, p in reverse.items()} for m in MODES}
    # Labels enter only after the queues and policies have frozen their outputs.
    labels = labels_of(r)
    support = {row[0]: row[1] for row in r["measured"]}
    num, den = r["request"]["time_base"]
    reachable = hit(labels, dict.fromkeys(qs, support))
    out = dict(support_count=len(support), supported=sorted(reachable), unsupported=sorted(labels.keys()-reachable),
               raw_hash=digest(r), excluded={x: {q: sorted(votes[q][x].exclude) for q in qs} for x in names},
               matrix=nomination_grid(votes, names, labels), pair={})
    for partner, choices in arms.items():
        pair = "A"+partner
        refs = {x: hit(labels, choices[x]) for x in pair}
        a, b = refs.values()
        merged = a | b
        bins = dict(A_only=sorted(a-b), peer_only=sorted(b-a), both=sorted(a & b),
                    neither=sorted(labels.keys()-merged), reachable_neither=sorted(reachable-merged))
        measures = {name: evaluate(labels, row, support, k, num/den, refs) for name, row in choices.items()}
        base = set(measures["local"]["hit"])
        check(choices["union"] == choices["local"], "veto leaked into peer")
        for x in pair:
            after = set(measures["unsafe_"+x]["hit"])
            measures["unsafe_"+x]["vs_local"] = dict(lost=sorted(base-after),
                                                         gained=sorted(after-base),
                                                         net_loss=len(base)-len(after))
        out["pair"][pair] = dict(contribution=bins, complementary_ceiling=[len(merged), len(labels)],
            unique_addresses_by_query={q: {x: sorted(set(choices[x][q])-set(choices[y][q]))
                                            for x, y in permutations(pair)} for q in qs},
            union_pre_cap={q: len(set(choices["A"][q]+choices[partner][q])) for q in qs},
            arms=measures)
    out["reversed_BA_posthoc"] = {m: dict(picks=p, hit=sorted(hit(labels, p)))
                                  for m, p in sensitivity.items()}
    return out


def time_policy(r, k):
    qs = [x["id"] for x in r["request"]["queries"]]
    output = {}
    def bench(fn):
        ws, cs = [], []
        for _ in range(21):
            w, c = perf_counter_ns(), process_time_ns()
            result = fn()
            ws.append(perf_counter_ns()-w)
            cs.append(process_time_ns()-c)
        return result, [median(ws)/1000, median(cs)/1000]

    def setup():
        panels = []
        for q in qs:
            v = authorize_record(r, q, k)
            panels.append(v.add(propose(v, r, "A")).add(propose(v, r, "B")))
        return panels

    panels, output["AB_admission_and_local_masks"] = bench(setup)
    for m in MODES:
        _, output[m] = bench(lambda: [select(p, m) for p in panels])
    return output


def run():
    result, costs = {}, {}
    for path in sorted((ROOT/"raw").glob("*.json")):
        r = json.loads(path.read_text())
        for k in (3, 4):
            key = r["case"]+"@"+str(k)
            result[key] = build(r, k)
            if "--write" in sys.argv:
                costs[key] = time_policy(r, k)
            z = result[key]["pair"]["AB"]
            print(key, {name: arm["recall"][0] for name, arm in z["arms"].items()})
    path = ROOT/"results.json"
    check(len(result) == 12, "incomplete replication")
    if "--write" in sys.argv:
        path.write_bytes(encode(result)+b"\n")
        (ROOT/"policies_us.json").write_text(json.dumps(costs, indent=2)+"\n")
    else:
        check(json.loads(path.read_text()) == result, "replay mismatch")


if __name__ == "__main__":
    run()
