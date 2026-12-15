"""Independently compare frozen baseline outputs and exercise proposal invariants."""
from dataclasses import replace
from pathlib import Path
import json
import sys


def run(q3):
    sys.path.insert(0, str(q3))
    from scope import HostScope, admit, counterfactual, pool_for, select
    previous = json.loads((q3.parent/"aks-l-qcsf2/events/results.json").read_text())["cases"]
    tested = parity = peer_losses = 0
    for f in sorted((q3/"raw").glob("*.json")):
        r = json.loads(f.read_text())
        if not isinstance(r,dict) or not {"measured","result","fusion","request","case"} <= r.keys():
            continue
        for k in (3,4):
            base = previous.get(f"{r['case']}@{k}")
            if base:
                parity += 1
                for q in r["request"]["queries"]:
                    qi = q["id"]
                    panel = pool_for(r,qi,k)
                    for algo, name in (("A","qcsf1"),("B","fusion")):
                        assert select(panel,algo) == base["arms"][name]["picks"][qi], (f,k,qi,algo)
            for q in r["request"]["queries"]:
                qi = q["id"]
                for other in ("B","C"):
                    p = pool_for(r,qi,k,other)
                    a, b = p.votes
                    assert p.inspect(-1)["state"] == "unknown"
                    # Labels are evaluation only. Deleting them leaves the proposal and audit intact.
                    unlabeled = {**r, "labels":[]}
                    assert p == pool_for(unlabeled,qi,k,other)
                    for mode in ("A",other,"union","local","soft","protect","marginal"):
                        result = select(p,mode)
                        assert len(set(result)) == len(result) <= k
                        assert set(result) <= set(a.order) | set(b.order)
                        assert result == select(p,mode)
                    assert select(p,"local") == select(p,"union")
                    for owner, peer in ((a,b),(b,a)):
                        globally = counterfactual(p,owner.role)
                        assert not(set(globally) & owner.exclude)
                        conflicts = owner.exclude & set(peer.order)
                        for i in conflicts:
                            info = p.inspect(i)
                            assert info["state"] == "sample_only"
                            assert info["by_role"][owner.role] == "local_exclusion"
                            assert info["by_role"][peer.role] == "nominated"
                        assert tuple(select(p,peer.role)) == peer.order
                        peer_losses += len(conflicts)
                    # Legitimate narrower host grants retain the fact there was a sampled
                    # address but block selection from it. A stale binding cannot be reused.
                    if p.support:
                        first = p.support[0]
                        proof = HostScope(p.binding,(first.pts+1,p.binding.span[1]))
                        assert admit(p.binding,p.support,proof).inspect(first.ordinal)["state"] == "blocked"
                        try:
                            admit(replace(p.binding,stream=p.binding.stream+1),p.support,proof)
                        except ValueError:
                            pass
                        else:
                            raise AssertionError("cross-stream grant")
                    tested += 1
    assert parity == 10, parity
    print(json.dumps(dict(baseline_a_b_conditions=parity, deterministic_panels=tested,
                          directional_nomination_conflicts=peer_losses),sort_keys=True))


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent)
