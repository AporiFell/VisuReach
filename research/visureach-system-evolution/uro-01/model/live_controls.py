"""Opt-in real model lifecycle negatives; use only immutable local Q6 assets."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from trial import prepare, Pool, ScopedCheckpoint, spec, require
from host import trace


def run(weights):
    pool = Pool(weights, resident=True)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        video,meta = prepare("short", root)

        def request(task, *, authorize=None):
            grant = dict(task_id=task, scope="whole-stream0", source=meta["source"])
            with ScopedCheckpoint(video,grant,allowed_root=root,enable=["qcsf"],observer=False,
                                  pool=pool,weights=weights,authorize=authorize) as c:
                result = c.run("Only nominate", trace([
                    dict(calls=[spec("qcsf",0)],parallel=False),
                    dict(stop="UNKNOWN",reason="no original")]))
            return result,c

        baseline,cp=request("a")
        first,=baseline["view"]["history"]
        require(first["eligible"] and not first["receipts"] and cp.timers["loads"]==1,"first call")
        require(pool.bundle and cp.adapters.model is None,"model not released from task")
        require(not any((cp.adapters.features.used,cp.adapters.rgb.used,cp.adapters.text.used)),"cache")
        # In-memory test-only fixture: bump a tensor's mutation counter without changing any value.
        net=pool.bundle[0]
        next(net.parameters()).add_(0)
        changed,cp=request("b")
        row,=changed["view"]["history"]
        require(row["error"] and not row["eligible"] and not row["receipts"] and
                not cp.timers["resident_hits"] and pool.bundle is None, "stale model accepted")
        del net
        recovered,cp=request("c")
        row,=recovered["view"]["history"]
        require(row["eligible"]==first["eligible"] and cp.timers["loads"]==1,"did not recover")
        denied,cp=request("d",authorize=lambda req:"algorithm" not in req)
        require(denied["status"]=="BLOCKED" and pool.bundle is None and not cp.timers,"revoked")
        pool.close()
    print("PASS: fresh private caches, detected tensor version change, clean reload, revoked grant")


if __name__=="__main__":
    run(Path(sys.argv[1]))
