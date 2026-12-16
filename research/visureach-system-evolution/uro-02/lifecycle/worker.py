"""One complete Q6 request per process. No direct fixture replay."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from leases import Checkpoint, LeasingCheckpoint, source_digest
from checkpoint import Limits, trace
from test_checkpoint import ask, STOP, LOOK, REF


def run(path, case, cap):
    path = Path(path)
    grant = dict(task_id="uro2-lifecycle", source=source_digest(path), scope="whole:stream0:v1")
    cls = Checkpoint if cap is None else LeasingCheckpoint
    options = {} if cap is None else {"raster_cap":cap}
    bounds = [[0,1000],[800,2400],[1600,3200],[0,1000]]
    if case == "wide":
        bounds = [[0,17500],[24500,38500],[31500,56000],[0,17500]]
    if case == "once":
        bounds = bounds[:1]
    rois = [[0,0,160,120],[144,40,168,136],[48,40,224,120],[0,0,160,120]]
    actions = [ask("grid",5,method="equal",levels=[5]), LOOK]
    actions.extend(ask("fine",32,bounds_pts=b,roi=r) for b,r in zip(bounds,rois))
    actions.extend([dict(disclose=dict(images=[REF])), STOP])
    with cls(path, grant, allowed_root=path.parent, enable=("grid","fine"), ew_root=os.environ["Q5_EW"],
             **options) as cp:
        report = cp.run("Review",trace(actions),mode="regression",
                        limits=Limits(observations=1,context_images=1,context_bytes=2<<20))
        history = report["view"]["history"]
        assert report["reason"] == STOP["reason"] and len(history) == len(bounds)+1, (report["reason"],report["decisions"],[(h["error"],h["status"]) for h in history])
        assert all(h["error"] is None for h in history), [h["error"] for h in history]
        proof, = history[0]["receipts"]
        assert proof["semantic_support"] == "requires_independent_review"
        assert (proof["ordinal"],proof["pts"],proof["stream"],proof["time_base"]) == (0,0,0,"1/1000")
        assert cp.stats()["mcp"]["originals"] == report["budgets"]["context"]["images"] == 1
        calls = []
        for h in history[1:]:
            assert not h["receipts"]
            result = h["result"]
            counts = result["receipt"]["stage_counts"]
            emitted = counts.pop("raster_emitted_by_decoder")
            raw = cp.artifact(h["request"]["call_id"],"catalog.json")
            cov = result["receipt"]["coverage"]
            calls.append(dict(support=cov["support_pts"], outputs=cov["output_pts"],
                emitted=emitted, computed=counts["dimension_windows_computed"],
                catalog=sha256(raw).hexdigest(), nominated=len(result["candidates"]),
                logical=sha256(json.dumps(result, sort_keys=True, allow_nan=False).encode()).hexdigest()))
        row = dict(case=case, cap=cap, source=grant["source"], verified_rgb=proof["sha256_rgb"],
                   status=report["status"], calls=calls, support=cp.metrics["fine_support_frames"],
                   emitted=sum(c["emitted"] for c in calls), mcp_originals=cp.stats()["mcp"]["originals"])
        if cap is not None:
            assert cp.store.closed and not (cp.store.pins or cp.store.entries or cp.store.payload)
            row.update(store=dict(cp.store.stats), edges=cp.store.events)
        return row


if __name__ == "__main__":
    print(json.dumps(run(**json.load(sys.stdin))))
