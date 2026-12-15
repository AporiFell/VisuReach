"""QCSF-4 research-only adapters. All inputs are host-granted; no file discovery or inference.

Selected addresses are proposals, not observations. The host decides the grant BEFORE
constructing an adapter and again before each dispatch/delivery. No grant is derived here.
"""
import importlib.util
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "aks-l-qcsf3/raw"


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


q3 = _load("q4_baseline_scope", "aks-l-qcsf3/scope.py")
selector = _load("q4_baseline_selector", "aks-l-qcsf/selector.py")

# Canonical, label-free projection of the six pinned Q3 snapshots. Bind measured
# values and proposals as well as addresses: swapping one scalar must invalidate replay.
FIELDS = ("request", "result", "measured", "fusion", "support_sha256")
PROJECTIONS = frozenset({
    "7b8c22522a3f87ca3122a8e0b7f014dcbb9beb590159fa5b34b468343b85985f",  # apollo124
    "5b562850ec648b0a0c9cea49edc84d046b9582bef5bb529f9258c5cf03f1855b",  # bunny298
    "2a65097472d3c2b1fd698021439a9157a9e80218524f90ec4ab1e6e8d9d8ccd3",  # controlled128
    "5f2f04b3f21f743dbdc60436f9ef6fb79b3c343ec716db94b08261316231b3a5",  # controlled256
    "aa6fdc1ed4bfcf858a70bc81f1136a33807389c19a591d2de3a9a160224740e8",  # controlled96+32
    "64a4ea64c47d7368e35dc4ace70e93c70a215618b3f09f52772e2e1c66876d64",  # greenland_nasa
})


def _check(req, name, source, scope, task_id, cap=4):
    q3.check(all(type(v) is str and v for v in (source, scope, task_id, req["query"]))
             and (req["source"], req["scope"], req["task_id"], req["algorithm"]) ==
             (source, scope, task_id, name), "foreign task, source, scope or adapter")
    k = req["limit"]
    q3.check(type(k) is int and 1 <= k <= cap, "invalid proposal budget")
    return k


def _answer(rows, *, excluded=(), reason="", metrics=None, status=None, **extra):
    return dict(status=status or ("UNKNOWN" if rows else "NOT_FOUND"),
                candidates=[dict(row, id=str(row["ordinal"]), selected=True) for row in rows],
                excluded=[str(i) for i in sorted(excluded)], local_reason=reason,
                metrics=metrics or {}, proposal_only=True, **extra)


def _positions(n, k):
    # Pinned catalog_search(mode='overview'), index.js:881-891. JS Math.round
    # is ties UP, not Python's even rounding. The 1-slot case is the first row.
    if n <= k:
        return list(range(n))
    d = max(1, k - 1)
    return [(2 * i * (n - 1) + d) // (2 * d) for i in range(k)]


def overview(indices, *, source, scope, task_id):
    """Mirror only the overview kernel on an ordered, already-authorized (ordinal, PTS) pool."""
    points = tuple((i, pts) for i, pts in indices)
    q3.check(all(type(i) is type(pts) is int and i >= 0 for i, pts in points)
             and all(a < b and p < q for (a, p), (b, q) in zip(points, points[1:])),
             "invalid or ambiguous support")

    def run(req):
        k = _check(req, "overview", source, scope, task_id, cap=30)
        rows = [dict(ordinal=points[j][0], pts=points[j][1]) for j in _positions(len(points), k)]
        return _answer(rows, status=None if rows else "NOT_SAMPLED",
                       metrics=dict(support_points=len(points)), origin="catalog_search.overview.kernel")
    return run


def _select(root, ordinals, scores, limit, depth):
    # selector.select checks the upstream file hash and launches its unchanged
    # CLI in isolation. No inference, model downloads or shared result cache.
    with tempfile.TemporaryDirectory() as name:
        a, b = Path(name) / "scores.json", Path(name) / "frames.json"
        a.write_bytes(q3.encode([scores]))
        b.write_bytes(q3.encode([ordinals]))
        (order,), stats = selector.select(root, a, b, count=limit, model="clip", depth=depth)
    q3.check(len(set(order)) == len(order) <= limit and set(order) <= set(ordinals)
             and all(type(i) is int for i in order), "AKS returned invalid addresses")
    return order, stats


def archive(record, aks_root, *, source, scope, task_id):
    """Replay a fixed Q3 projection. No label, archive filename, ground truth or oracle required.

    aks_root: directory containing the external, hash-locked frame_select.py;
    pass None to omit AKS rather than substituting the Q3 A queue.
    """
    frozen = json.loads(q3.encode({key: record[key] for key in FIELDS}))
    pin = q3.digest(frozen)
    q3.check(pin in PROJECTIONS and source == frozen["request"]["sha256"], "unbound archive")
    keys = [q["id"] for q in frozen["request"]["queries"]]
    support = {i: pts for i, pts, *_ in frozen["measured"]}
    glance = overview(support.items(), source=source, scope=scope, task_id=task_id)
    roles = {"peaks": "A", "events": "B", "delta": "C"}
    if aks_root is not None:
        aks_root = Path(aks_root).resolve()
        selector.checked(aks_root, "frame_select.py")

    def bind(name):
        def run(req):
            k = _check(req, name, source, scope, task_id)
            query = req["query"]
            if query not in keys or k not in ((4,) if name == "aks" else (3, 4)):
                return _answer([], status="NOT_APPLICABLE", origin=name)
            panel = q3.authorize_record(frozen, query, k)
            if name == "overview":
                answer = glance(req)
            elif name == "aks":
                scores = [x.cosine for x in panel.support]
                order, stats = _select(aks_root, list(support), scores, k, depth=2)
                rows = [dict(ordinal=i, pts=support[i], cosine=v)
                        for i, v in zip(support, scores) if i in order]
                q3.check(order == [r["ordinal"] for r in rows], "unexpected AKS order")
                answer = _answer(rows, metrics=dict(cli_wall_s=stats["wall_s"], cli_cpu_s=stats["cpu_s"]),
                                 origin=selector.PIN, selector_sha256=stats["sha256"], depth=2)
            else:
                vote = q3.propose(panel, frozen, roles[name])
                panel.add(vote)  # Enforce Q3 binding and cap; never mutate another provider.
                answer = _answer(json.loads(vote.original), excluded=vote.exclude,
                                 reason=vote.reason, origin="Q3." + vote.role)
            b = panel.binding
            answer["binding"] = dict(archive_sha256=pin, source=b.source, stream=b.stream,
                                      time_base=list(b.time_base), span=list(b.span),
                                      request_sha256=b.request, field_sha256=b.field,
                                      support_sha256=b.support, query=query, limit=k)
            return answer
        return run

    names = (["aks"] if aks_root is not None else []) + ["overview", *roles]
    return {name: bind(name) for name in names}
