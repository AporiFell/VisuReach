"""Isolated A/B audit stage on private output files, not a whole request."""
from pathlib import Path
from hashlib import sha256, file_digest
import argparse
import gzip
import io
import json
import os
import resource
import subprocess
import sys
import time
from audit_stream import digest_path

def io_stats():
    return {k:int(v) for k,v in (line.split(":") for line in Path("/proc/self/io").read_text().splitlines())}

def stats():
    r=resource.getrusage(resource.RUSAGE_SELF)
    return dict(wall=time.monotonic(),user=r.ru_utime,system=r.ru_stime,**io_stats())

def run(arm,paths):
    start=stats()
    result=[]
    for path in paths:
        compressed=path.name.endswith(".gz")
        t=stats()
        if arm=="A":
            raw=path.read_bytes()
            check=dict(length=len(raw),sha256=sha256(raw).hexdigest())
            if compressed:
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                    sub=file_digest(f,"sha256").hexdigest()
            else:sub=check["sha256"]
            del raw
        else:
            check,sub,_=digest_path(path,compressed)
        result.append(dict(name="gzip" if compressed else "routes",raw=check,content_digest=sub,
                           delta={k:v-t[k] for k,v in stats().items()}))
    end=stats()
    return dict(arm=arm,files=result,delta={k:v-start[k] for k,v in end.items()},
                maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                affinity=sorted(os.sched_getaffinity(0)),load=os.getloadavg())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("routes",type=Path);p.add_argument("measurements",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--worker",choices=("A","B"))
    a=p.parse_args()
    if a.worker:
        print(json.dumps(run(a.worker,(a.routes,a.measurements))))
        return
    results=[]
    for arm in ("A","B","B","A","B","A","A","B"):
        # Warm every member equally before each fresh process. No global drop_caches.
        for p in (a.routes,a.measurements):
            with p.open("rb") as f:
                while f.read(1<<20): pass
        r=json.loads(subprocess.check_output([sys.executable,"-B",__file__,str(a.routes),str(a.measurements),str(a.out),"--worker",arm]))
        results.append(r)
    def identity(r):
        return [(v["name"],v["raw"],v["content_digest"]) for v in r["files"]]
    if any(identity(r)!=identity(results[0]) for r in results):
        raise ValueError("exact audit output mismatch")
    with a.out.open("x") as f:
        json.dump(dict(storage="warm_pre-read",runs=results),f,indent=2)
        f.write("\n")
if __name__=="__main__":main()
