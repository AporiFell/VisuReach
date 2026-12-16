"""One real Q6 task. Full queue retained, no original or evidence requested."""
import json
from pathlib import Path
import sys
from strict import Checkpoint, StrictCheckpoint
from checkpoint import Limits, trace


def trajectory(case):
    cat = ["a cat", "a cup of coffee"]
    red = ["a red geometric object", "a blue moving shape"]
    swap = [red[0], "a green rectangle moving across the bottom of the image"]
    if case == "photo":
        return [("qcsf", n, cat) for n in (16, 17, 16)] + [
            ("qcsf", list(range(9)), cat),
            ("qcsf", [*range(8), 9, 10], cat),
            ("qcsf", [*range(8), 9, 10], cat[::-1]),
            ("events", [*range(8), 9, 10], cat[::-1])]
    if case == "evict":
        return [("qcsf", list(range(start, 16)), red) for start in (8, 0, 0, 8)]
    if case == "text":
        return [("qcsf", [0, 30, 59], q) for q in
                (red, swap, swap[::-1], red[:1], [" a red geometric object "],
                 red + red[:1], red)]
    if case != "short":
        raise ValueError(case)
    return [("qcsf", list(range(9)), q) for q in
            (red, swap, swap[::-1], red[:1], red + red[:1], red)] + [
        ("qcsf", list(range(1, 10)), red),
        ("events", list(range(1, 10)), red)]


def run(packet):
    case, arm = packet["case"], packet["arm"]
    path = Path(packet["media"])
    grant = dict(task_id="numeric-" + case, scope="whole:stream0:v1", source=packet["source"])
    options = dict(allowed_root=path.parent, enable=["qcsf", "events"],
                   observer=False, weights=Path(packet["weights"]),
                   feature_bytes={"short": 8 * 2048, "evict": 11 * 2048 + 512}.get(case, 16 << 20))
    if arm == "stock":
        cp = Checkpoint(path, grant, **options)
    elif arm in ("cold", "strict"):
        cp = StrictCheckpoint(path, grant, cold_features=arm == "cold", **options)
    else:
        raise ValueError(arm)
    actions = []
    for algorithm, support, texts in trajectory(case):
        grid = isinstance(support, int)
        n = support if grid else len(support)
        query = json.dumps({"texts": texts, "grid" if grid else "points": support})
        actions.append(dict(calls=[dict(algorithm=algorithm, query=query, limit=n*len(texts),
            gap="Unresolved location", expect="Independent proposals only")]))
    stop = dict(stop="UNKNOWN", reason="Proposals are not independent observations")
    with cp:
        r = cp.run("Locate", trace(actions + [stop]), mode="regression",
                   limits=Limits(candidates=512, context_bytes=4<<20, observations=0))
        hist = r["view"]["history"]
        assert r["reason"] == stop["reason"] and len(hist) == len(actions), r["decisions"]
        assert all(h["error"] is None and not h["receipts"] for h in hist), r["decisions"]
        results = [h["result"] for h in hist]
        assert all(out["status"] == "UNKNOWN" and out["proposal_only"] for out in results)
        return dict(case=case, arm=arm, outputs=results, stats=cp.stats()["adapters"],
                    feature_bytes=options["feature_bytes"], source=packet["source"])


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin)), allow_nan=False))
