"""Measure native candidate comparison plans for intact inputs (no relation inference)."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import sys
import time

def stamp():
    a=resource.getrusage(resource.RUSAGE_SELF);b=resource.getrusage(resource.RUSAGE_CHILDREN)
    return (time.monotonic(),a.ru_utime,a.ru_stime,b.ru_utime,b.ru_stime)

def delta(t):
    return dict(zip(("wall","self_user","self_sys","children_user","children_sys"),
                    (b-a for a,b in zip(t,stamp()))))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("media",type=Path,nargs="+")
    a=p.parse_args()
    ew=Path(os.environ["Q5_EW"]).resolve()
    import subprocess
    assert subprocess.check_output(["git","-C",ew,"rev-parse","HEAD"],text=True).strip()=="323df669bb806984e18c25b3a75756504d646491"
    sys.path.insert(0,str(ew))
    from evidenweft_runtime.relations import probe_source, comparison_plan
    research=Path(os.environ.get("URO5_RESEARCH",Path(__file__).resolve().parents[2]))
    expected=json.loads((research/"uro-03/academic/videomme_media_hashes.json").read_bytes())["sha256"]
    rows=[]
    for medium in a.media:
        t=stamp()
        stream,clock=probe_source(medium)
        probe=delta(t)
        if stream["sha256"]!=expected[medium.stem]:
            raise ValueError("not sealed benchmark source")
        n=len(clock)
        t=stamp()
        modes=comparison_plan(clock,"scale")
        calculate=delta(t)
        counts=Counter(pair for pairs in modes.values() for pair in pairs)
        windows=Counter(int(clock[i]["seconds"]//30) for i,j in counts)
        raw=sha256()
        for (i,j),m in sorted(counts.items()):
            raw.update(json.dumps((i,j,clock[i]["pts"],clock[j]["pts"],m),separators=(",",":")).encode()+b"\n")
        rows.append(dict(source=stream["sha256"],frames=n,edges=n-1,time_base=stream["time_base"],
                         last_frame_timestamp_s=clock[-1]["seconds"],probe=probe,plan=calculate,mode_counts={k:len(x) for k,x in modes.items()},
                         roots=len(counts),cross_native_windows=sum(int(clock[i]["seconds"]//30!=clock[j]["seconds"]//30) for i,j in counts),
                         unique_with_duplicate_modes=sum(v>1 for v in counts.values()),windows_with_roots=len(windows),
                         max_window_roots=max(windows.values(),default=0),max_pair_frame_separation=max((j-i for i,j in counts),default=0),
                         plan_multiplicity_sha256=raw.hexdigest(),raster_320_size=[320,max(8,round(320*stream["height"]/stream["width"]))]))
    with a.out.open("x") as f:
        json.dump(rows,f,indent=2);f.write("\n")
if __name__=="__main__":main()
