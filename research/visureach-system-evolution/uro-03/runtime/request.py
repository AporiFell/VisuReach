"""One isolated Q6 request, never fed a prior task's outputs."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

Q6 = Path(__file__).resolve().parents[2] / "aks-l-qcsf6"
sys.path.insert(0, str(Q6))
from checkpoint import Checkpoint, Limits, require, trace
from test_checkpoint import ask, STOP, LOOK, REF


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",",":"), allow_nan=False).encode()).hexdigest()


def run(packet):
    video = Path(packet["video"])
    grant = dict(task_id=packet["task"], source=packet["source"], scope="whole:stream0:v1")
    heavy = packet["kind"] == "relations"
    names = ("full","relations") if heavy else ("grid",)
    actions = [ask("full", 2),ask("relations", 4)] if heavy else [ask("grid",4,method="equal",levels=[4])]
    actions += [LOOK, dict(disclose=dict(images=[REF])), STOP]
    revoked = Path(packet["cancel"])
    def allowed(req):
        return not revoked.exists() and all(req[k] == v for k,v in grant.items())
    with Checkpoint(video, grant, allowed_root=video.parent, enable=names, authorize=allowed,
                    ew_root=os.environ["Q5_EW"] if heavy else None) as cp:
        sequence=trace(actions)
        def provider(view):
            if packet["pause"] and len(view["history"])==1:
                import time
                require(cp.stats()["extensions"]["full_frames"]==17,"not actually started")
                revoked.with_suffix(".ready").touch()
                cutoff=time.monotonic()+20
                while not revoked.exists():
                    require(time.monotonic()<cutoff,"cancel handshake timed out")
                    time.sleep(.001)
            return sequence(view)
        result = cp.run("Independent inspection", provider, mode="regression",
                        limits=Limits(calls=2, candidates=6, observations=1, context_images=1,
                                      context_bytes=1<<20, samples=None, features=None))
        if cp.revoked or not allowed(grant):
            return {"cancelled":True}
        history = result["view"]["history"]
        require(result["reason"] == STOP["reason"] and result["status"] == "UNKNOWN"
                and all(h["error"] is None for h in history)
                and [h["request"]["algorithm"] for h in history] == list(names), "incomplete execution")
        receipt, = history[0]["receipts"]
        require(allowed(receipt) and receipt["reference"] and receipt["sha256_rgb"] == packet["oracle"]
                and receipt["pts"] == receipt["ordinal"] == receipt["stream"] == 0
                and receipt["semantic_support"] == "requires_independent_review"
                and result["budgets"]["context"]["images"] == 1, "incorrect original")
        proof = {k:receipt[k] for k in ("source","stream","ordinal","pts","time_base","sha256_rgb","semantic_support")}
        work = cp.stats()
        check = dict(outputs=digest([(h["result"],h["eligible"],h["status"]) for h in history]),
                     proof=proof, task=grant["task_id"], calls=result["metrics"]["calls"])
        if heavy:
            counts = work["extensions"]
            require(counts["full_frames"] == counts["relation_frames"] == 17 and
                    counts["evolution_records"] == 28 and not history[1]["result"]["candidates"],
                    "support or semantic drift")
            routes = json.loads(cp.artifact("c2","routes.json"))
            measures = json.loads(gzip.decompress(cp.artifact("c2","measurements.json.gz")))
            check.update(routes=digest(routes), measurements=digest(measures), full=17,
                         relations=17, evolution=28)
        else:
            require(history[0]["result"]["planned_only"] and len(history[0]["eligible"])==4, "grid changed")
        return dict(check=check, work=work, budgets=result["budgets"], originals=work["mcp"]["originals"],
                    receipt_id_digest=sha256(receipt["reference"].encode()).hexdigest())


if __name__=="__main__":
    print(json.dumps(run(json.load(sys.stdin)), allow_nan=False))
