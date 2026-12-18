"""External replay driver. Workers receive one action at a time through Session.observe."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

import psutil

from closure import Grant, digest, wire
from experiment2 import PINS
from proof import proof_natural
from planner import require
from run import decode_meter, delta, stats
from session import session

MEDIA = {"298":"4ZK-m01XSQ8", "381":"GWNzRtKzIRA", "644":"EVBCLAaflaw"}


def trajectory(n, follow=None):
    yield "R0", 60, 72
    yield "R0", 60, 72
    yield "R0", 58, 83
    yield "R3", 60, 66
    yield "R4", 60, 66
    yield "amr", 58, 83
    yield "dacf", 0, n-1
    yield "R0", 940, 952
    yield "R0", n-23, n-10
    yield "R0", n-23, n-10
    if n == 1156:
        yield "R0", 0, n-1
        yield "E", 945, 953
    elif follow is not None:
        # Derived from an actual earlier answer. The execution session does not
        # know about this optional client or its future calls.
        i = follow["index"]
        yield "R3", i-8, i+8
        yield "R4", i-8, i+8


def emit(**values):
    print(wire(values).decode(), flush=True)


def worker(args, lane):
    start = stats()
    name = MEDIA[args.case]
    src = (args.media/(name+".mp4")).resolve()
    grant = Grant("shared-fixed-"+args.case, PINS[name], 1)
    with tempfile.TemporaryDirectory() as d:
        meter, decode, logs = decode_meter(Path(d), src)
        with meter, session(src, grant, lambda g:g == grant, lane,
                            screen=not args.no_screen) as task:
            def counters():
                if task.baseline:
                    return task.baseline.report if not hasattr(task, "_reported") else {}
                if task.shared:
                    return task.shared.snapshot()
                return task.state.visual.snapshot() if task.state else {}
            n = len(task.pts)
            emit(kind="prepare", clock=task.binding, frames=n, source=task.meta,
                 bindings=task.bindings, probe=task.probe, counters=counters(),
                 decode=decode(), cost=delta(start))
            task._reported = True
            follow = {} if lane in ("D","E") and n != 1156 else None
            for k,(op,i,j) in enumerate(trajectory(n,follow),1):
                if k > args.rounds:
                    break
                first = stats()
                log_index = len(logs)
                a,b = task.pts[i],task.pts[j]
                reply = task.observe(op,a,b)
                data = reply.pop("data")
                require(reply["status"] == "COMPUTED", "missing operation")
                findings = (len(data) if op == "E" else
                            len(data["candidate_pts"]) if op == "amr" else
                            len(data["edges"]) if op == "dacf" else
                            sum(len(r[-1]["measurements"] if op == "R0" else r[-1]) for r in data))
                if op == "dacf" and follow is not None:
                    # One predeclared external chooser, no labels or QA. Top
                    # tile change between 5% and 10% of the source, first tie.
                    follow["index"] = max(range(n//20,n//10),
                        key=lambda x:max(data["edges"][x]["tile_mad"]))
                h = digest(data)
                del data
                emit(kind="round", k=k, query=[op,a,b], result=h, findings=findings,
                     receipt=reply, counters=counters(), handoff=task.handoff,
                     decode=decode(log_index), cost=delta(first), cumulative=delta(start))
                if k == 1 and not args.no_proof:
                    first = stats()
                    task.guard()
                    proof = proof_natural(src,task.meta,task.clock)
                    task.guard()
                    emit(kind="proof", proof=proof, cost=delta(first), cumulative=delta(start))
        emit(kind="done", cost=delta(start), analysis=decode())


def supervise(args, lane):
    begin=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="watch-") as d:
        root=Path(d)
        with (root/"events").open("wb") as out,(root/"private").open("wb") as err:
            cmd=[sys.executable,"-B",__file__,str(args.media),args.case,lane,
                 "--worker","--rounds",str(args.rounds)]
            if args.no_proof:
                cmd.append("--no-proof")
            if args.no_screen:
                cmd.append("--no-screen")
            p=subprocess.Popen(cmd, stdout=out,stderr=err,env=dict(os.environ,TMPDIR=d),
                               start_new_session=True)
            proc=psutil.Process(p.pid)
            rss=pss=disk=samples=0
            stop=None
            before_followup = None
            observed_size = 0
            while p.poll() is None:
                if before_followup is None and out.tell()!=observed_size:
                    observed_size = out.tell()
                    # Everything sampled through the last pre-follow-up tick.
                    if b'"kind":"round","k":10,' in (root/"events").read_bytes():
                        before_followup = dict(rss=rss,pss=pss,disk=disk,samples=samples)
                samples+=1
                r=s=b=0
                try:
                    for z in [proc]+proc.children(recursive=True):
                        try:
                            m=z.memory_full_info()
                            r+=m.rss
                            s+=m.pss
                        except (OSError,psutil.Error):
                            pass
                    for f in root.rglob("*"):
                        if f.is_file():
                            b+=f.stat().st_blocks*512
                except (OSError,psutil.Error):
                    pass
                rss,pss,disk=max(rss,r),max(pss,s),max(disk,b)
                if time.monotonic()-begin>args.limit or rss>7600<<20:
                    stop="wall" if rss<=7600<<20 else "rss"
                    os.killpg(p.pid,signal.SIGKILL)
                    p.wait()
                    break
                time.sleep(.1)
        records=[json.loads(x) for x in (root/"events").read_bytes().splitlines(keepends=True)
                 if x.endswith(b"\n")]
        if p.returncode and not stop:
            print((root/"private").read_text()[-2400:],file=sys.stderr)
        status=stop or ("complete" if p.returncode==0 and records[-1]["kind"]=="done" else "error")
        return dict(case=args.case,lane=lane,screen=not args.no_screen,events=records,status=status,
                    prefix_sample=before_followup,
                    sampled=dict(wall=time.monotonic()-begin,rss=rss,pss=pss,disk=disk,samples=samples))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("media",type=Path)
    parser.add_argument("case",choices=MEDIA)
    parser.add_argument("lanes")
    parser.add_argument("--limit",type=int,default=620)
    parser.add_argument("--rounds",type=int,default=12)
    parser.add_argument("--no-proof",action="store_true")
    parser.add_argument("--no-screen",action="store_true")
    parser.add_argument("--worker",action="store_true")
    args=parser.parse_args()
    if args.worker:
        os.sched_setaffinity(0,{1,2,3,4})
        worker(args,args.lanes)
    else:
        os.sched_setaffinity(0,{0})
        for lane in args.lanes:
            result=supervise(args,lane)
            emit(**result)
            print(args.case,lane,result["status"],round(result["sampled"]["wall"],2),
                  file=sys.stderr,flush=True)
            require(result["status"]=="complete","incomplete worker")


if __name__=="__main__":
    main()
