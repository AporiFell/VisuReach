"""Paired live Q6 workloads, generated controls only. No archived inputs."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from lease import HERE, VSE, EW, Checkpoint, ReuseCheckpoint, source_digest
from checkpoint import trace, Limits
from test_checkpoint import moving, ask, STOP, LOOK, REF
sys.path.insert(0, str(VSE/"aks-l-qcsf5"/"bench"))
from process_meter import launch, wire

FILES = {"full":["catalog.json","receipt.json","wave.json"],"dacf":["scan.json","gap.json"],
         "relations":["relations-receipt.json","routes.json","measurements.json.gz"],
         "fine":["catalog.json"]}
BIG = 8 << 20
TIGHT = 17*320*192*3


def workload(case):
    if case == "once":
        return [ask("grid",5,method="equal",levels=[5]),LOOK,
                ask("fine",32,bounds_pts=[0,1000],roi=[0,0,160,120])]
    bounds = [[0,1000],[800,2400],[1600,3200],[0,1000]]
    if case=="wide":
        bounds = [[0,17500],[24500,38500],[31500,56000],[0,17500]]
    rois = [[0,0,160,120],[144,40,168,136],[48,40,224,120],[0,0,160,120]]
    first,second = ("relations","dacf") if case=="reverse" else ("dacf","relations")
    fine = [ask("fine",32,bounds_pts=b,roi=r) for b,r in zip(bounds,rois)]
    return [ask("grid",5,method="equal",levels=[5]),LOOK,ask("full",8),
            ask(first),fine[0],ask(second),*fine[1:]]


def worker(path, case, cap, oracle, *, model=None):
    path = Path(path)
    actions = workload(case) + [dict(disclose=dict(images=[REF])),STOP]
    grant = dict(task_id="uro3-artifacts", source=source_digest(path), scope="whole:stream0:v1")
    cls, options = (Checkpoint,{}) if cap is None else (ReuseCheckpoint,dict(raster_cap=cap))
    if model is not None:
        cls, extra = model
        options.update(extra)
        if "addresses" in options:
            actions[0]=ask("grid",len(options["addresses"]),method="predeclared")
        support = [0,1,2,3,4,5,6,7,8]
        texts = ["a moving object","two blocks close to each other"]
        actions.insert(2,ask("qcsf",18,points=support,texts=texts))
        actions.insert(-2,ask("events",18,points=support,texts=texts))
    names = tuple(dict.fromkeys(a["calls"][0]["algorithm"] for a in actions if "calls" in a))
    with cls(path,grant,allowed_root=path.parent,enable=names,ew_root=os.environ["Q5_EW"],**options) as cp:
        report = cp.run("Review",trace(actions),mode="regression",
                        limits=Limits(observations=1,context_images=1,context_bytes=2<<20))
        history = report["view"]["history"]
        assert report["reason"]==STOP["reason"] and len(history)==len(actions)-3,report["decisions"]
        assert all(h["error"] is None for h in history), [(h["request"],h["error"]) for h in history]
        proof, = history[0]["receipts"]
        assert proof["semantic_support"]=="requires_independent_review" and proof["reference"]
        assert proof["source"]==grant["source"] and proof["sha256_rgb"]==oracle
        assert (proof["ordinal"],proof["pts"],proof["stream"],proof["time_base"])==(0,0,0,"1/1000")
        assert cp.stats()["mcp"]["originals"]==report["budgets"]["context"]["images"]==1
        checks = dict(source=grant["source"],verified={k:v for k,v in proof.items() if k!="reference"},
                      status=report["status"],calls=[])
        if model is not None:
            support_ids = support
        emits, support, dims, full, evolution = 0,0,0,0,None
        for i,h in enumerate(history):
            req, result = h["request"],h["result"]
            cid,name = req["call_id"],req["algorithm"]
            if i:
                assert not h["receipts"]
            if name in ("qcsf","events"):
                assert result["status"]=="UNKNOWN" and result["proposal_only"] and result["support"]==support_ids
                result.pop("metrics",None)
            if name=="fine":
                counts=result["receipt"]["stage_counts"]
                emits += counts.pop("raster_emitted_by_decoder")
                dims += counts["dimension_windows_computed"]
                support += len(result["receipt"]["coverage"]["support_pts"])
            if name=="full":
                full=result["full_frames"]
                assert full==cp.metrics["full_frames"]==17
            if name=="relations":
                assert result["receipt"]["raster_count"]==full and not result["candidates"]
                evolution = result["receipt"]["evolution_records"]
            if name=="dacf":
                assert result["plan"]["advisory_only"] and not result["candidates"]
            row = dict(id=cid,algorithm=name,logical=sha256(wire(result)).hexdigest())
            for fname in FILES.get(name,()):
                raw = cp.artifact(cid,fname)
                doc = json.loads(gzip.decompress(raw) if fname.endswith(".gz") else raw)
                if fname in ("scan.json","receipt.json"):
                    del doc["seconds"]
                normalized = wire(doc).replace(str(cp.measures.folder).encode(),b"<task>").replace(
                    str(path.parent).encode(),b"<source>")
                row[fname] = sha256(normalized).hexdigest()
            checks["calls"].append(row)
        row = dict(case=case,cap=cap,checks=checks,extensions=dict(cp.metrics),mcp=cp.stats()["mcp"],
                   roi_emitted=emits,roi_supported=support,dimension_windows=dims,
                   full_index=full,evolution=evolution)
        if cap is not None:
            assert cp.raster_store.closed and not (cp.raster_store.pins or cp.raster_store.payload)
            assert emits==cp.physical["roi_emitted"] and support==cp.physical["roi_supported"]
            assert cp.physical["global_supported"]==2*full
            row.update(physical=dict(cp.physical),by_call=cp.by_call,store=dict(cp.raster_store.stats),
                       edges=cp.raster_store.events,stream=cp.stream,decoder_version_sha256=cp.version)
        if model is not None:
            row.update(semantic=cp.stats()["adapters"],lifecycle=dict(cp.timers),batches=cp.batches,
                       vector_edges=cp.store.events,vector_stats=dict(cp.store.stats))
        global_emitted = 2*full if cap is None else cp.physical["global_emitted"]
        assert cp.metrics["relation_frames"]==cp.metrics["dacf_frames"]==full
        row["analysis_plane_outputs"]=full+global_emitted+emits
    if model is not None:
        assert cp.store.closed and not cp.store.payload and not cp.store.pins
        row["vector_released"] = True
        if getattr(cp,"plan",None):
            assert cp.plan.store.closed and not cp.plan.store.payload and not cp.plan.store.pins
            row.update(native=cp.live.stats(),attest=cp.live.attest,clock=cp.plan.metrics,
                       clock_store=dict(cp.plan.store.stats),clock_released=True)
    return row


def main():
    import numpy, cv2, psutil, platform
    result = dict(baseline="960f806af62e8410dd8e60a48c29f384caa1001d",ew=EW,
                python=platform.python_version(),numpy=numpy.__version__,cv2=cv2.__version__,
                psutil=psutil.__version__,ffmpeg=subprocess.check_output(
                    ["ffmpeg","-version"],text=True).splitlines()[0],rows=[])
    with TemporaryDirectory() as folder:
        normal = moving(Path(folder)/"moving.mkv")
        wide = Path(folder)/"wide.mkv"
        subprocess.run(["ffmpeg","-v","error","-i",normal,"-vf","setpts=N*3.5/TB","-r","2/7",
                        "-fps_mode","cfr","-c:v","ffv1","-threads","1","-fflags","+bitexact",wide],check=True)
        for case,caps in [("mixed",[None,BIG,BIG,None,TIGHT]),("wide",[BIG,None,TIGHT]),
                          ("reverse",[None,BIG]),("once",[BIG,None])]:
            path = wide if case=="wide" else normal
            oracle = sha256(subprocess.check_output(["ffmpeg","-v","error","-noautorotate",
                "-i",path,"-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"])).hexdigest()
            expected = None
            for cap in caps:
                row = launch(HERE/"bench.py",dict(path=str(path),case=case,cap=cap,oracle=oracle))
                print(case,cap,row["analysis_plane_outputs"],row["evolution"],row["cost"]["wall_ns"]/1e9,
                      row.get("edges",[]),file=sys.stderr,flush=True)
                assert row["checks"]["status"]=="UNKNOWN"
                assert row["roi_supported"]=={"wide":43,"once":17}.get(case,68)
                assert row["dimension_windows"]=={"wide":15,"once":3}.get(case,12)
                if case in ("mixed","reverse"):
                    assert row["evolution"]==28
                if expected is None:
                    expected=row["checks"]
                assert expected==row["checks"], (expected,row["checks"])
                if cap==BIG:
                    assert row["roi_emitted"]==17 and row["analysis_plane_outputs"]==(
                        17 if case=="once" else 51)
                result["rows"].append(row)
    print(json.dumps(result,sort_keys=True,indent=2))


if __name__=="__main__":
    if "--suite" in sys.argv:
        main()
    else:
        print(json.dumps(worker(**json.load(sys.stdin))))
