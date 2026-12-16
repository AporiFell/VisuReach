"""Stock parse vs disposable index rebuild on an already authorized sealed routes file."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time
from hashlib import sha256

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"agent"))
from lifecycle import Disk, Pages, encode
from rebuild import recover

def metrics():
    r=resource.getrusage(resource.RUSAGE_SELF)
    return [time.monotonic(),r.ru_utime,r.ru_stime]
def snapshot():
    return {k.strip(":"):int(v) for k,v,*_ in (row.split() for row in
        Path("/proc/self/smaps_rollup").read_text().splitlines()[1:]) if k in ("Pss:","Pss_Anon:","Pss_File:","Rss:","Private_Dirty:","Private_Clean:")}

def identity(rows,n):
    selected=[]
    for key,gen in rows:
        size=n[key]
        ks=sorted({p for p in (0,1,size//2,max(0,size-2),size-1) if p<size})
        page=[val for val in gen(ks)]
        if len(page)!=len(ks):raise ValueError("projection differs")
        selected.append((key,size,ks,sha256(encode(page)).hexdigest()))
    return selected

def run(path, expected, raw, arm):
    t=metrics()
    mem0=snapshot()
    keys=("E","R0","R1","R3","R4","spatial")
    if arm=="A":
        buf=path.read_bytes()
        if len(buf)!=raw["length"] or sha256(buf).hexdigest()!=raw["sha256"]:raise ValueError("invalid seal")
        doc=json.loads(buf)
        del buf
        if (doc["source_sha256"],doc["time_base"])!=(expected["source"],expected["time_base"]):
            raise ValueError("input binding")
        counts=dict(Counter(row["channel"] for p,rows in doc["per_pts"].items() for row in rows if int(p)==row["pts"][0]))
        counts.update(E=len(doc["evolution"]),spatial=sum(len(x) for x in doc["domains_by_pts"].values()))
        def page(k,inds):
            if k=="E": it=iter(doc["evolution"])
            elif k=="spatial":it=(row for rows in doc["domains_by_pts"].values() for row in rows)
            else: it=(row for p,rows in doc["per_pts"].items() for row in rows if int(p)==row["pts"][0] and row["channel"]==k)
            pick=set(inds)
            for j,row in enumerate(it):
                if j in pick:yield row
        pairs=identity([(k,lambda inds,k=k:page(k,inds)) for k in keys],counts)
        mem1=snapshot()
        info={}
    else:
        with tempfile.TemporaryDirectory(dir=os.environ["URO4_SPILL_ROOT"]) as d:
            s=Disk(d,Counter(),cap=2<<20)
            try:
                with path.open("rb") as f:info=recover(f,raw,expected["source"],expected["time_base"],s)
                s.path=path
                s.stats["routes"]=raw
                pairs=identity([(k,lambda inds,k=k:(Pages(s,k)[j:j+1][0] for j in inds)) for k in keys],s.count)
                info["index_storage_bytes"]=s.dbfile.stat().st_size
                info["page_read_bytes"]=s.stats["page_bytes"]
                mem1=snapshot()
            finally:s.close()
    return dict(arm=arm,phases=dict(zip(("wall","user","sys"),[v-u for u,v in zip(t,metrics())])),
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                memory_before_kib=mem0,memory_after_kib=mem1,identity=pairs,info=info)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("path",type=Path);p.add_argument("seal",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--worker",choices=("A","B"))
    a=p.parse_args()
    lock=json.loads(a.seal.read_bytes())
    if a.worker:
        print(json.dumps(run(a.path,lock["verification"],lock["native_files"]["c4/routes.json"],a.worker)))
        return
    rows=[]
    for arm in "ABBA":
        with a.path.open("rb") as f:
            while f.read(1<<20):pass
        rows.append(json.loads(subprocess.check_output([sys.executable,"-B",__file__,str(a.path),str(a.seal),str(a.out),"--worker",arm])))
    if any(r["identity"]!=rows[0]["identity"] for r in rows):
        raise ValueError("sealed route replay mismatch")
    with a.out.open("x") as f:json.dump(rows,f,indent=2);f.write("\n")
if __name__=="__main__":main()
