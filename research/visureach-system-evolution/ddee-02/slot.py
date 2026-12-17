"""Shared-host handoff: bounded dedicated lane, no detached workers left alive."""
import argparse
import json
from pathlib import Path
import sys
import time

from experiment2 import monitor
from closure import wire
from planner import require

def run(out,nat,u4,seconds):
    start=time.monotonic()
    end=start+seconds
    def group(name,path,case,lanes,queries,proof,repeat,per):
        ref=None
        with (out/(name+".jsonl")).open("x") as file:
            for j in range(repeat):
                for lane in lanes[::(-1 if j else 1)]:
                    remaining=end-time.monotonic()-1
                    if remaining<=0:
                        return False
                    try:
                        row=monitor(path,case,lane,queries,proof,min(per,remaining))
                    except TimeoutError:
                        print(name,j,lane,"stopped",file=sys.stderr,flush=True)
                        return False
                    e=row["evidence"]
                    goods=([z["digest"] for z in row["rows"]],e and [e["seals"],e["verdicts"]])
                    if ref is None:ref=goods
                    exact=ref==goods
                    file.write(wire(dict(row,repeat=j,exact=exact)).decode()+"\n")
                    file.flush()
                    print(name,j,lane,round(row["sampled"]["wall"],3),exact,file=sys.stderr,flush=True)
                    require(exact,"differential failure")
        return True
    report={}
    report["298-short"] = group("298-short",nat,"298",["B","D","D-cold"],3,True,2,23)
    if end-time.monotonic() > 51:
        report["U4-raster"] = group("U4-raster",u4,"u4",["C","C-raster","C-features"],0,False,1,16)
    if end-time.monotonic() > 47:
        report["U4-ADE"] = group("U4-ADE",u4,"u4",["A","D","E"],0,False,1,15)
    if end-time.monotonic() > 35:
        report["U4-one"] = group("U4-one",u4,"u4",["A","B","D"],1,True,1,11)
    print(wire(dict(result=report,wall=time.monotonic()-start)).decode(),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("natural",type=Path)
    p.add_argument("control",type=Path)
    p.add_argument("--seconds",type=int,default=165)
    a=p.parse_args()
    require(20<=a.seconds<=170 and a.out.is_dir(),"bounded dedicated slot only")
    run(a.out,a.natural.resolve(),a.control.resolve(),a.seconds)
