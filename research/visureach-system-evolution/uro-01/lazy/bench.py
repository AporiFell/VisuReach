"""Complete fresh-process request pairs, plus an independent untimed RGB oracle."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time

CASES = ["no_open","grid_only","exact","catalog","mixed","full_exact"]
def need(value, msg):
    if not value:
        raise RuntimeError(msg)


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()


def generate(root):
    src = root/"source.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x96:rate=10:duration=2.4",
                    "-threads","1","-c:v","libx264","-pix_fmt","yuv420p","-video_track_timescale",
                    "1000",src],check=True)
    return src


def worker(path, case, lazy):
    from route import LazyCheckpoint,source_digest
    from checkpoint import Limits,trace
    from test_checkpoint import ask,STOP,LOOK,REF
    grant = dict(task_id="uro-open",source=source_digest(path),scope="whole:stream0:v1")
    grid = ask("grid",5,method="equal",levels=[5])
    off = dict(call_id="c1",id="5")
    look = dict(LOOK,inspect=[off])
    disclose = dict(disclose=dict(images=[off]))
    catalog = ask("navigation",30)
    steps = {"no_open":[], "grid_only":[grid], "exact":[grid,look,disclose],
             "catalog":[catalog], "mixed":[grid,look,catalog,ask("navigation",mode="wave"),
                                          disclose,dict(LOOK,inspect=[dict(call_id="c2",id="0")])],
             "full_exact":[ask("full",4),LOOK,dict(disclose=dict(images=[REF]))]}[case]
    with LazyCheckpoint(path,grant,lazy=lazy,allowed_root=path.parent,enable=["grid","navigation","full"]
            if case=="full_exact" else ["grid","navigation"],ew_root=os.getenv("Q5_EW")) as cp:
        r = cp.run("Retrieve original pixels; do not infer events",trace([*steps,STOP]),
                   limits=Limits(context_bytes=2<<20,context_images=1),mode="regression")
        history = r["view"]["history"]
        need(r["reason"]==STOP["reason"] and all(not h["error"] for h in history), str(r["decisions"]))
        outputs = [h["result"] for h in history]
        if case=="full_exact":
            need(outputs[0]["full_frames"]==24 and len(json.loads(cp.artifact("c1","receipt.json"))["measurements"])==24,
                 "full support changed")
        if case in ("catalog","mixed"):
            ids = [row["ordinal"] for row in outputs[int(case=="mixed")]["candidates"]]
            need(0 in ids and 5 not in ids, "expected ordinal 5 to be outside the catalogue")
        if case=="mixed":
            # Previously verified evidence must remain visible in the same task after promotion.
            journal, = (Path(cp.live._folder.name)/"cache/active-journal-v3").glob("*.jsonl")
            events = [json.loads(s) for s in journal.read_text().splitlines() if s]
            goal, = [e for e in events if e["event"]=="goal"]
            delivered = [e for e in events if e["event"]=="delivery_request"]
            need(len(delivered)==2 and all(e["task_id"]==goal["task_id"] for e in delivered)
                 and delivered[0]["frames"][0]["evidence_id"]==history[0]["receipts"][0]["reference"],
                 "promotion lost active task or receipt")
    m = cp.live.stats()
    refs = cp.live.attest
    expected = 2 if case=="mixed" else int(case in {"exact","full_exact"})
    need(len(refs)==expected and m["starts"].count("decode")==expected*2,"missing independent decoder")
    need(m["index_starts"]==int(case in {"catalog","mixed"} or
                                (not lazy and case in {"exact","full_exact"})), "wrong index count")
    need(m["opens"]==int(case not in {"no_open","grid_only"}) and
         m["promotions"]==int(lazy and case=="mixed"), "wrong opening")
    need(r["budgets"]["context"]["images"]==int(bool(expected)), "context mismatch")
    if lazy and expected:
        need(refs[0]["in_catalog"] is None, "deferred nomination cannot be negative")
    public = [{k:v for k,v in a.items() if k!="in_catalog"} for a in refs]
    return dict(case=case,lazy=lazy,source=grant["source"],mcp=m,images=refs,
                full=cp.metrics.get("full_frames",0),grid_clock=cp.stats()["adapters"].get("probes",0),
                result_sha=digest([outputs, public, r["budgets"]["discovery"],r["budgets"]["observation"],
                                   r["budgets"]["context"]["images"],r["reason"]]))


def run(src, case, lazy):
    import psutil
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter()
    with tempfile.TemporaryFile() as out:
        with subprocess.Popen([sys.executable,"-B",__file__,"--worker",str(src),case,str(int(lazy))],
                              stdout=out) as proc:
            peak = 0
            root = psutil.Process(proc.pid)
            while proc.poll() is None:
                rss = 0
                try:
                    for p in [root,*root.children(recursive=True)]:
                        try:
                            rss += p.memory_info().rss
                        except psutil.NoSuchProcess:
                            pass
                except psutil.NoSuchProcess:
                    pass
                peak = max(peak,rss)
                time.sleep(.01)
            elapsed = time.perf_counter()-start
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            need(proc.returncode==0,"failed request "+case)
        out.seek(0)
        return json.load(out) | dict(wall_s=round(elapsed,5),peak_sampled_rss_mib=round(peak/(1<<20),3),
            cpu_s=round(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,5))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker",nargs=3)
    parser.add_argument("--pairs",type=int,default=2)
    parser.add_argument("--out",type=Path,default=Path("results.json"))
    args=parser.parse_args()
    if args.worker:
        src,case,lazy=args.worker
        print(json.dumps(worker(Path(src),case,bool(int(lazy)))))
        return
    need(args.pairs>=1 and os.environ.get("Q5_EW"), "positive --pairs and Q5_EW required")
    with tempfile.TemporaryDirectory() as d:
        src=generate(Path(d))
        rows=[]
        for repeat in range(args.pairs):
            for case in CASES:
                for lazy in ((False,True) if repeat%2==0 else (True,False)):
                    row=run(src,case,lazy)
                    rows.append(row | {"repeat":repeat})
                    print(case, lazy, row["wall_s"],row["mcp"]["starts"],flush=True)
                need(rows[-1]["result_sha"]==rows[-2]["result_sha"], "output drift: "+case)
        raw=subprocess.check_output(["ffmpeg","-v","error","-noautorotate","-i",src,"-map","0:v:0",
                                     "-fps_mode","passthrough","-pix_fmt","rgb24",
                                     "-f","rawvideo","-"])
        stride=160*96*3
        need(len(raw)==24*stride, "external source length")
        for row in rows:
            for pic in row["images"]:
                k=pic["source_frame"]
                need(pic["pts"]==k*100 and pic["time_base"]=="1/1000" and
                     hashlib.sha256(raw[k*stride:(k+1)*stride]).hexdigest()==pic["rgb"],"RGB or PTS mismatch")
        for case in CASES:
            need(len({row["result_sha"] for row in rows if row["case"]==case})==1, "repeat drift")
    import cv2,numpy,PIL,psutil
    env=dict(python=platform.python_version(),numpy=numpy.__version__,Pillow=PIL.__version__,
             opencv=cv2.__version__,psutil=psutil.__version__,node=subprocess.check_output(["node","-v"],text=True).strip(),
             ffmpeg=subprocess.check_output(["ffmpeg","-version"],text=True).splitlines()[0])
    args.out.write_text(json.dumps(dict(rows=rows,env=env,external_rgb_verified=True),indent=2)+"\n")


if __name__=="__main__":
    main()
