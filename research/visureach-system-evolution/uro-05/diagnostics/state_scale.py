"""Storage/E-kernel capacity control only; synthetic exact PTS, no media or proof."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
from hashlib import sha256
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

H=Path(__file__).resolve().parent
R=Path(os.environ.get("URO5_RESEARCH",H.parents[1])).resolve()
sys.path[:0]=[str(H.parent/"agent"),str(R/"uro-04/relations"),str(R/"long-video/full")]

def rows(groups):
    from test_lifecycle import witness
    for b in range(groups):
        a=b*4+1
        x=witness(a,a+1,"approaching",0)
        alt=witness(a,a+1,"comotion",1,False)
        y=witness(a+1,a+2,"separating",0)
        z=witness(a+2,a+3,"approaching",8)
        w=witness(a+2,a+3,"direction_changed",2)
        yield from (x,alt,y,z,w)

def digest(doc):
    from lifecycle import encode
    h=sha256()
    stats={}
    for k,x in doc.items():
        h.update(encode(k)+b"\0")
        if k in ("chains","extended"):
            count=0
            for item in x:
                h.update(encode(item)+b"\n")
                count+=1
            stats[k]=count
        else:
            h.update(encode(x)+b"\n")
            stats[k]=x
    return h.hexdigest(),stats

def cost():
    r=resource.getrusage(resource.RUSAGE_SELF)
    return dict(wall=time.monotonic(),user=r.ru_utime,system=r.ru_stime,
                **{k:int(v) for k,v in (x.split(":") for x in Path("/proc/self/io").read_text().splitlines())})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path);p.add_argument("--worker",choices=("A","B"));p.add_argument("--groups",type=int)
    a=p.parse_args()
    if a.worker:
        import test_lifecycle
        from lifecycle import Disk,join
        native=test_lifecycle.r.build_evolution
        t=cost(); stats=Counter()
        if a.worker=="A":
            result=digest(native(list(rows(a.groups))))
        else:
            with TemporaryDirectory(dir=os.environ["URO4_SPILL_ROOT"]) as d:
                s=Disk(d,stats,cap=128<<10)
                try:
                    w=s.arm("R3")
                    w.extend(rows(a.groups))
                    result=digest(join(native,s)(w))
                    s.db.commit()  # measure materialized database, not only spilled dirty pages
                finally:s.close()
        print(json.dumps(dict(arm=a.worker,groups=a.groups,input_records=5*a.groups,identity=result[0],outputs=result[1],
                              delta={k:v-t[k] for k,v in cost().items()},rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                              spill=stats,affinity=sorted(os.sched_getaffinity(0)))))
        return
    all_=[]
    for groups in (256,2048,8192):
        cohort=[json.loads(subprocess.check_output([sys.executable,"-B",__file__,str(a.out),"--worker",mode,"--groups",str(groups)]))
                for mode in "ABBA"]
        assert len({r["identity"] for r in cohort})==1 and all(r["outputs"]["extended"]==groups for r in cohort)
        assert all(r["spill"]["R3_last_use"]==4*groups and r["spill"]["endpoint_cache_peak_encoded"]<=128<<10
                   for r in cohort if r["arm"]=="B")
        all_+=cohort
    with a.out.open("x") as f:json.dump(all_,f,indent=2); f.write("\n")

if __name__=="__main__":main()
