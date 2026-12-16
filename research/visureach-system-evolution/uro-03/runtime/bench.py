"""Cold independent Q6 workers, measured together, one process per grant."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter_ns as now, process_time_ns, sleep
from hashlib import sha256
import psutil

from admission import Backfill, FIFO, Job, MIB, relation_payload

HERE = Path(__file__).resolve().parent
Q6 = HERE.parents[1]/"aks-l-qcsf6"
sys.path.insert(0,str(Q6))
from checkpoint import require, source_digest
from test_checkpoint import moving

# Fixed generated fixture, known dimensions and support, not general defaults.
KINDS = {"heavy1":"relations", "heavy2":"relations", "light":"grid"}
PAYLOAD = relation_payload(320,192,[i/5 for i in range(17)])
R = {"relations": 320*MIB + PAYLOAD, "grid": 224*MIB}
POLICIES = {"serial": (1,704), "bounded": (2,576), "wide": (2,704), "classed": (2,576), "adaptive": (2,704)}


def cpu():
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return c.ru_utime + c.ru_stime


def tree(proc,seen):
    total = 0
    try:
        root = psutil.Process(proc.pid)
        for p in [root]+root.children(recursive=True):
            try:
                total += p.memory_info().rss
                seen.add((p.pid,p.create_time()))
            except psutil.NoSuchProcess:
                pass
    except psutil.NoSuchProcess:
        pass
    return total


def launch(packet):
    output = TemporaryFile()
    try:
        with TemporaryFile() as src:
            src.write(json.dumps(packet).encode())
            src.seek(0)
            proc = subprocess.Popen([sys.executable,"-B",str(HERE/"request.py")],
                    stdin=src,stdout=output,env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",
                    OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="2",MKL_NUM_THREADS="2"))
    except BaseException:
        output.close()
        raise
    return proc,output


def batch(spec, policy, *, cancel_active=None):
    slots, limit = POLICIES[policy]
    q = (Backfill(slots,limit*MIB,policy=="adaptive") if policy in ("classed","adaptive")
         else FIFO(slots,limit*MIB))
    seen = set()
    rss = 0
    active, records = {}, {}
    peak = gap = polls = 0
    events = []
    admin, child = process_time_ns(),cpu()
    start = prior = now()
    for key,kind in KINDS.items():
        q.enqueue(Job(key,R[kind]))
    while active or q.wait:
        while (job:=(q.choose(rss) if isinstance(q, Backfill) else q.admit())) is not None:
            key=job.task
            cancel=Path(spec["video"]).parent/("cancel-"+key)
            record = records[key] = dict(wait_ns=now()-start, reservation_bytes=job.credit,
                                         sampled_peak_bytes=0, kind=KINDS[key], prior_sampled_rss=rss)
            try:
                p,f=launch(dict(spec,kind=KINDS[key],task=key,cancel=str(cancel),pause=(key==cancel_active)))
            except BaseException:
                q.reaped(key,success=False)
                for worker,fd in active.values():
                    worker.wait()
                    fd.close()
                raise
            active[key]=p,f
            events.append([key,"start",q.reserved])
        rss=0
        tick=now()
        gap=max(gap,tick-prior)
        prior=tick
        polls+=1
        for key,(p,f) in list(active.items()):
            record=records[key]
            if key==cancel_active and "signal_ns" not in record:
                marker=Path(spec["video"]).parent/("cancel-"+key)
                if marker.with_suffix(".ready").exists():
                    require(q.cancel(key)=="DRAINING","premature release")
                    record["signal_ns"]=now()-start
                    marker.touch()
                    events.append([key,"DRAINING",q.reserved])
            v=tree(p,seen)
            record["sampled_peak_bytes"]=max(record["sampled_peak_bytes"],v)
            rss+=v
            if p.poll() is None:
                continue
            del active[key]
            f.seek(0)
            data=f.read()
            f.close()
            record.update(completion_ns=now()-start, returncode=p.returncode)
            try:
                output=json.loads(data)
                ok = p.returncode == 0 and output.get("originals") == 1 and "check" in output
            except (ValueError,AttributeError):
                ok=False
            state=q.reaped(key,success=ok)
            events.append([key,state,q.reserved])
            record["state"]=state
            if state=="CANCELLED":
                require(p.returncode==0 and output=={"cancelled":True},"cancel mismatch")
                record["signal_to_reap_ns"]=record["completion_ns"]-record["signal_ns"]
            if state=="COMPLETED":
                record.update(output)
        peak=max(peak,rss)
        if active:
            sleep(.004)
    end=now()
    require(q.reserved==0 and all(r["state"]==("CANCELLED" if key==cancel_active else "COMPLETED")
            for key,r in records.items()),str(q.state))
    return dict(policy=policy, wall_ns=end-start, cpu_s=cpu()-child,
                supervisor_cpu_ns=process_time_ns()-admin, jobs=records, events=events,
                rss_peak_bytes=peak, sample_max_gap_ns=max(gap,end-prior), samples=polls,
                sampled_processes=len(seen),worker_starts=len(records),max_reserved=q.peak, slots_used=q.peak_slots, budget_mib=limit)


def fixture(root):
    video=moving(root/"motion.mkv")
    pixels=subprocess.check_output(["ffmpeg","-v","error","-i",video,"-frames:v","1",
                                     "-pix_fmt","rgb24","-f","rawvideo","-"])
    return dict(video=str(video),source=source_digest(video),oracle=sha256(pixels).hexdigest())


def validate(rows):
    reference={}
    ids=set()
    for row in rows:
        policy=row["policy"]
        require(1<=row["slots_used"]<=POLICIES[policy][0] and row["max_reserved"]<=row["budget_mib"]*MIB,
                "admission drift")
        if policy not in ("classed","adaptive"): require([e[0] for e in row["events"] if e[1]=="start"] == list(KINDS), "FIFO drift")
        for key,j in row["jobs"].items():
            require(j["check"]==reference.setdefault(key,j["check"]), "output changed: "+key)
            require(j["receipt_id_digest"] not in ids and j["originals"]==1,"shared evidence")
            ids.add(j["receipt_id_digest"])
        a,b=(row["jobs"][k]["check"] for k in ("heavy1","heavy2"))
        require(all(a[k]==b[k] for k in a if k!="task"),"inconsistent identical heavy tasks")
    return len(ids)


def main():
    rows=[]
    with TemporaryDirectory() as directory:
        spec=fixture(Path(directory))
        for rep,order in enumerate([list(POLICIES),list(POLICIES)[::-1]]):
            for policy in order:
                r=batch(spec,policy)
                rows.append(dict(r,repeat=rep))
                print(policy,round(r["wall_ns"]/1e9,3),round(r["cpu_s"],3),
                      round(r["rss_peak_bytes"]/MIB,2),file=sys.stderr,flush=True)
                validate(rows)
        cancellation=batch(spec,"bounded",cancel_active="heavy1")
        require(cancellation["events"][1][1]=="DRAINING" and cancellation["events"][2]==["heavy1","CANCELLED",0],"release")
        require(cancellation["jobs"]["heavy2"]["check"]["evolution"]==28,"recovery")
    print(json.dumps(dict(rows=rows,cancellation=cancellation,independent_originals=validate(rows)),indent=2))


if __name__=="__main__":
    main()
