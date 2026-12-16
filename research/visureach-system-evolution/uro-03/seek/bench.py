"""Paired live VisuReach 0.6/Q6 via fixed trusted lookups (no QA inference)."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import platform
import random
import resource
import subprocess
import sys
import tempfile
import time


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


def addresses(n):
    need(n>=25,"insufficient frames")
    rng=random.Random(303)
    fixed=[1,n//2,n-2]
    cluster=[3*n//4+j for j in range(3)]
    return fixed + rng.sample([i for i in range(n) if i not in fixed+cluster],2) + cluster


def run_worker(path, arm, case, ids, pin, *, rejected_png=0):
    from route import LazyCheckpoint, source_digest
    from test_checkpoint import ask, STOP, LOOK
    from checkpoint import trace, Limits
    need(source_digest(path)==pin, "source changed")
    grant=dict(task_id="uro3-seek",scope="whole:stream0:v1",source=pin)
    need(arm in ["full","lazy","shared","key","tiny"],"arm")
    need(case in ["direct","promote","fault"],"case")
    plan=ask("grid",len(ids),method="predeclared")
    def inspect(which, call="c1"):
        return dict(LOOK,inspect=[dict(call_id=call,id=str(i)) for i in which])
    steps=[plan,inspect(ids)]
    if case=="promote":
        # Repeat explicit discovery after actual navigation. The second call
        # has its own observation reservation, even for the same address.
        steps=[plan,inspect(ids[:1]),ask("navigation",4,order="overview"),inspect(ids[1:]),
               plan,inspect(ids[:1],"c3"),
               dict(disclose=dict(images=[dict(call_id="c1",id=str(ids[0]))]))]
    times=[]
    with LazyCheckpoint(path,grant,allowed_root=path.parent,enable=["grid","navigation"],
            lazy=arm!="full",addresses=ids,share=arm in {"shared","key","tiny"},
            key_hint=arm=="key",cap=1 if arm=="tiny" else 32<<20,
            fault=ids[-1] if case=="fault" else None) as cp:
        verifier=cp.live.verify
        def measured(req,candidate):
            start=time.monotonic_ns()
            result=verifier(req,candidate)
            times.append(time.monotonic_ns()-start)
            return result
        cp.live.verify=measured
        r=cp.run("Inspect exact source pixels; no semantic conclusion",trace([*steps,STOP]),
                 limits=Limits(context_bytes=16<<20,context_images=1, observations=len(ids) + int(case=="promote")),mode="regression")
        history=r["view"]["history"]
        need(r["reason"]==STOP["reason"] and len(history)==(3 if case=="promote" else 1)
             and all(not h["error"] for h in history), repr(r["decisions"]))
        need(len(history[0]["receipts"])==len(ids),"unverified originals "+repr(r["decisions"]))
        if case=="promote":
            previous=history[0]["receipts"][0]
            repro,=history[2]["receipts"]
            need(repro["sha256_rgb"]==previous["sha256_rgb"] and
                 cp.live.image(previous)==cp.live.image(repro),"promoted image mismatch")
        attest=cp.live.attest
        need([x["source_frame"] for x in attest]==ids+ids[:int(case=="promote")],"address loss")
        need(all(x["time_base"]==history[0]["result"]["time_base"] for x in attest),"timebase drift")
        cache=Path(cp.live._folder.name)/"cache"
        manifest=[json.loads(p.read_text()) for p in cache.rglob("manifest.json") if p.parent.name.startswith(pin)]
        index=None
        if manifest:
            doc,=manifest
            index=dict(samples=len(doc["pool"]),source_frames=doc["source_frame_count"],
                       counts=doc["nomination_counts"],sampling=doc["sampling"])
        results=[h["result"] for h in history]

    m=cp.live.stats()
    events=m["starts"]
    need(m["index_starts"]==int(arm=="full" or case=="promote") and
         m["promotions"]==int(case=="promote" and arm!="full"),"index count")
    need(len(m["decoded"])==events.count("decode") and
         all(x["errors"]==0 for x in m["decoded"]), "incomplete decoder telemetry")
    need(sum(x["encoded"] for x in m["decoded"])==2*len(attest)-events.count("png_hit")+rejected_png,
         "independent PNG verification missing")
    if case=="fault":
        need(events.count("seek_attempt")>events.count("seek_accepted"),"seek did not fail")
    need(cp.plan.store.closed and not cp.plan.store.payload and not cp.plan.store.pins and not cp.plan.store.metadata and cp.plan.key is None,"clock retained")
    public=[{k:v for k,v in x.items() if k!="in_catalog"} for x in attest]
    return dict(case=case,arm=arm,source=pin,mcp=m,images=attest,index=index,verify_ns=times,
                clock=cp.plan.metrics,lease=dict(cp.plan.store.stats),
                result_sha=digest([results,public,r["budgets"]["discovery"],r["budgets"]["observation"],
                                      r["budgets"]["context"]["images"],r["reason"]]))


def run(src,arm,case,ids,pin,entry=__file__):
    import psutil
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    start=time.perf_counter()
    with tempfile.TemporaryFile() as out:
        with subprocess.Popen([sys.executable,"-B",entry,"--worker",str(src),arm,case,json.dumps(ids),pin],
                              stdout=out) as proc:
            peak=0
            root=psutil.Process(proc.pid)
            while proc.poll() is None:
                rss=0
                try:
                    for p in [root,*root.children(recursive=True)]:
                        try:
                            rss+=p.memory_info().rss
                        except psutil.NoSuchProcess:
                            pass
                except psutil.NoSuchProcess:
                    pass
                peak=max(peak,rss)
                time.sleep(.01)
            elapsed=time.perf_counter()-start
            after=resource.getrusage(resource.RUSAGE_CHILDREN)
            need(proc.returncode==0,"failed request "+case+" "+arm)
        out.seek(0)
        return json.load(out)|dict(wall_s=round(elapsed,5),peak_sampled_rss_mib=round(peak/(1<<20),3),
            cpu_s=round(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,5))


def oracle(path,ids,rows):
    # Separate from MCP and time measurements. FFmpeg from frame zero, no seek.
    meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v",
                   "-show_entries","stream=index,time_base,width,height:frame=pts","-of","json",path]))
    stream,=meta["streams"]
    need(stream["index"]==0 and len(meta["frames"])==rows[0]["clock"]["frames"],"clock mismatch")
    expr="+".join(f"eq(n\\,{n})" for n in sorted(ids))
    raw=subprocess.check_output(["ffmpeg","-v","error","-xerror","-noautorotate","-i",path,
        "-map","0:v:0","-vf","select="+expr+",format=rgb24","-fps_mode","passthrough",
        "-pix_fmt","rgb24","-f","rawvideo","-"])
    stride=stream["width"]*stream["height"]*3
    need(len(raw)==stride*len(ids),"oracle length")
    pixels={n:hashlib.sha256(raw[i*stride:(i+1)*stride]).hexdigest() for i,n in enumerate(sorted(ids))}
    for row in rows:
        for pic in row["images"]:
            k=pic["source_frame"]
            need(pic["pts"]==meta["frames"][k]["pts"] and pic["time_base"]==stream["time_base"]
                 and pic["rgb"]==pixels[k],"source mismatch")
    return stream


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--worker",nargs=5)
    p.add_argument("--video",type=Path)
    p.add_argument("--sha")
    p.add_argument("--pairs",type=int,default=1)
    p.add_argument("--case",choices=("direct","promote","fault"),default="direct")
    p.add_argument("--arms",nargs="+",default=["full","lazy","shared","key"])
    p.add_argument("--out",type=Path,default=Path("results.json"))
    a=p.parse_args()
    if a.worker:
        src,arm,case,ids,pin=a.worker
        print(json.dumps(run_worker(Path(src),arm,case,json.loads(ids),pin)))
        return
    src=a.video.resolve(strict=True)
    with src.open("rb") as f:
        need(hashlib.file_digest(f,"sha256").hexdigest()==a.sha,"unrecognized media")
    meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v",
        "-show_entries","stream=index,nb_frames,duration,width,height,codec_name","-of","json",src]))
    s,=meta["streams"]
    ids=addresses(int(s["nb_frames"]))
    if a.case=="promote":
        ids=[ids[1],ids[2]]
    elif a.case=="fault":
        ids=[ids[1]]
    need(a.pairs>=1,"invalid pairs")
    rows=[]
    for rep in range(a.pairs):
        for arm in a.arms[::1 if rep%2==0 else -1]:
            row=run(src,arm,a.case,ids,a.sha)
            rows.append(row|dict(repeat=rep))
            print(rep,a.case,arm,row["wall_s"],row["cpu_s"],row["mcp"]["starts"],flush=True)
            need(row["result_sha"]==rows[0]["result_sha"],"output drift")
    stream=oracle(src,ids,rows)
    import cv2,numpy,PIL,psutil
    env=dict(python=platform.python_version(),numpy=numpy.__version__,Pillow=PIL.__version__,
             opencv=cv2.__version__,psutil=psutil.__version__,node=subprocess.check_output(["node","-v"],text=True).strip(),
             ffmpeg=subprocess.check_output(["ffmpeg","-version"],text=True).splitlines()[0])
    a.out.write_text(json.dumps(dict(rows=rows,env=env,stream=stream|s,ids=ids,external_rgb_verified=True),
                                 indent=2)+"\n")


if __name__=="__main__":
    main()
