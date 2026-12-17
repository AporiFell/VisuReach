"""Dry-run budget decision. Never changes default dispatch."""
from collections import Counter
from dataclasses import dataclass, asdict
import json
import os
from pathlib import Path
import shutil
import sys

M=1<<20


@dataclass(frozen=True)
class Budget:
    cpus: float
    available: int
    disk: int
    concurrent: int=1
    state_cap: int=768*M
    raster_cap: int=384*M
    rgb_cap: int=384*M


def select(width,height,clock,budget,*,reviewed=False,allow_two=False):
    if (not reviewed or not clock or any(type(x)!=int or x<=0 for x in
        (width,height,budget.concurrent,budget.available,budget.disk,budget.state_cap,
         budget.raster_cap,budget.rgb_cap)) or not 0<budget.cpus<float('inf')
        or any(i!=f['frame'] or type(f['pts'])!=int or f['seconds']<0
               or (i and clock[i-1]['pts']>=f['pts']) for i,f in enumerate(clock))):
        return dict(mode='BLOCKED',reason='unknown binding, clock or budget')
    pixels=320*max(8,round(height*320/width))
    largest=max(Counter(int(f['seconds']//30) for f in clock).values())
    raw=4*pixels*len(clock)
    window=3*pixels*largest
    available=budget.available//budget.concurrent
    disk=budget.disk//budget.concurrent
    cpus=budget.cpus/budget.concurrent
    result=dict(pixels=pixels,frames=len(clock),raster=raw,largest_rgb=window,
                cpus=cpus,available=available,disk=disk,budget=asdict(budget))
    reasons=[]
    def decision(mode,reason):
        return dict(**result,mode=mode,reasons=reasons+[reason])
    # Explicit conservative planning reserves, not OS limits. No assumption
    # that pixels alone bound number of routes or transient allocations.
    if cpus<1 or window>min(384*M,budget.rgb_cap) or disk<2*1024*M:
        return decision('BLOCKED','insufficient slot, CPU or scratch reserve')
    if raw>min(384*M,budget.raster_cap) or len(clock)>1000000 or budget.state_cap<768*M:
        reasons.append('A raster or state reserve unavailable')
    elif available>=raw+768*M+1024*M+6*window:
        if not allow_two:
            reasons.append('experimental two-window opt-in disabled')
        elif cpus<2 or 2*window>min(384*M,budget.rgb_cap) or available<raw+768*M+2048*M+12*window:
            reasons.append('second slot CPU, RGB or working reserve unavailable')
        else:
            return decision('two A','explicit research opt-in')
        return decision('A','serial reviewed configuration')
    else:
        reasons.append('insufficient A working reserve')
    if disk>=raw+3*1024*M and available>=1536*M+6*window:
        return decision('joint','external fallback with full support')
    return decision('BLOCKED','no fallback reserve')


def host():
    cg=Path('/sys/fs/cgroup')
    q,p=(cg/'cpu.max').read_text().split()
    cpu=len(os.sched_getaffinity(0))
    mem=(cg/'memory.max').read_text().strip()
    if mem=='max':
        import psutil
        available=psutil.virtual_memory().available
    else:
        available=int(mem)-int((cg/'memory.current').read_text())
    return Budget(cpu if q=='max' else min(cpu,int(q)/int(p)),available,
                  shutil.disk_usage(os.environ['TMPDIR']).free)


if __name__=='__main__':
    from worker import bind
    bind()
    from evidenweft_runtime import indexing
    from trials import verify,NAMES
    src=Path(sys.argv[1])
    meta,clock=indexing.probe_source(src)
    # Only a known digest authorizes a natural budget evaluation. No execution.
    reviewed=any(verify(src,c)=='matched' for c in NAMES)
    print(json.dumps(select(meta['width'],meta['height'],clock,host(),reviewed=reviewed)))
