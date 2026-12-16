"""Natural D1–D6 substage control; not a full task or a proof run."""
import argparse
from hashlib import sha256,file_digest
import json,os,resource,subprocess,sys,tempfile,time
from pathlib import Path
from d1_fast import activate

def rusage():
    a=resource.getrusage(resource.RUSAGE_SELF); b=resource.getrusage(resource.RUSAGE_CHILDREN)
    io={k:int(v) for k,v in (s.split(":") for s in Path("/proc/self/io").read_text().splitlines())}
    return dict(wall=time.monotonic(),user=a.ru_utime,sys=a.ru_stime,
                child_user=b.ru_utime,child_sys=b.ru_stime,**io)
def run(args):
    sys.path.insert(0,os.environ["Q5_EW"])
    import evidenweft_runtime as ew
    import cv2
    cv2.setNumThreads(1)
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        t=rusage()
        with activate(args.arm) as c:
            manifest=ew.index_full_source(args.media,d,runtime_root=args.runtime,fps_mode="all_real_pts",frame_limit=0)
        u=rusage()
        measured={k:v-t[k] for k,v in u.items()}
        checks={}
        for f in [*d.glob("*.json"),*(d/"checkpoints").glob("window-*.json")]:
            j=json.loads(f.read_bytes())
            if f.name=="receipt.json":j.pop("seconds")
            raw=json.dumps(j,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
            checks[f.name]=sha256(raw.replace(str(d).encode(),b"<task>")).hexdigest()
        many=sha256(); count=0; pixels=0
        for f in sorted((d/"checkpoints").glob("*.png")):
            with f.open("rb") as file:
                many.update(f.name.encode()+b"\0"+file_digest(file,"sha256").digest())
            count+=1; pixels+=f.stat().st_size
        checks["png"]=many.hexdigest()
        allocated=sum(p.stat().st_blocks*512 for p in d.rglob("*") if p.is_file())
        return dict(arm=args.arm,measured=measured,frames=len(manifest["pool"]),
                    windows=manifest["analysis_windows"],checks=checks,checkpoint_count=count,
                    checkpoint_png_bytes=pixels,final_allocated_disk_bytes=allocated,
                    high_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    d1=c,load_at_end=os.getloadavg(),affinity=sorted(os.sched_getaffinity(0)))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("media",type=Path);p.add_argument("runtime",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--arm",choices=("off","joint"))
    a=p.parse_args()
    if a.arm:
        print(json.dumps(run(a),allow_nan=False));return
    rows=[]
    for x in ("off","joint","joint","off"):
        with a.media.open("rb") as f: file_digest(f,"sha256")
        rows.append(json.loads(subprocess.check_output([
          sys.executable,"-B",__file__,str(a.media),str(a.runtime),str(a.out),"--arm",x])))
    same=all(r["checks"]==rows[0]["checks"] for r in rows)
    with a.out.open("x") as f:json.dump(dict(exact=same,rows=rows),f,indent=2); f.write("\n")
    if not same:raise RuntimeError("D1 full-output mismatch")
if __name__=="__main__":main()
