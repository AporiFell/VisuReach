"""Observe atomic URO-04 research receipts without opening images or media."""
import argparse,json,os,resource,time
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--seconds",type=int,default=1500);p.add_argument("--period",type=float,default=.6)
    a=p.parse_args()
    start=time.monotonic()
    seen={}; workers={}
    with a.out.open("x",buffering=1) as out:
        while time.monotonic()-start<a.seconds:
            for stage in a.root.glob("*/stage"):
                key=stage.parent
                if key not in workers:workers[key]=len(workers)
                page=key/"pages.json"
                try:
                    if not page.exists(): continue
                    st=stage.stat()
                    stat=page.stat()
                    phase=stage.read_text()
                    if phase!="relations":continue
                    d=json.loads(page.read_bytes())
                except (OSError,json.JSONDecodeError):continue
                pair=(d.get("step"),d.get("pairs_done"),d.get("frames"),d.get("spatial_windows_done"))
                if seen.get(key)==pair:continue
                seen[key]=pair
                wanted=("pairs_planned","pairs_done","frames","spatial_windows_done","spool_read_bytes","step","raw_cache_peak_bytes","photo_cache_peak_bytes")
                print(json.dumps(dict(worker=workers[key],elapsed_after_relations=max(0,(stat.st_mtime_ns-st.st_mtime_ns)/1e9),
                                      **{k:d.get(k) for k in wanted})),file=out)
            time.sleep(a.period)
        r=resource.getrusage(resource.RUSAGE_SELF)
        print(json.dumps(dict(observer_user=r.ru_utime,observer_sys=r.ru_stime,sample_seconds=a.period)),file=out)
if __name__=="__main__":main()
