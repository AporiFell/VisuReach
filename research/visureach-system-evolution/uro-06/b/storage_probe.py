"""Capture a generated URO-04 native trace in RAM, then replay only its state operations.

Not a video-throughput experiment. No original or derived media, task IDs, outputs,
or authorization are persisted. Includes ordered lookups plus byte comparisons;
excludes document generation, codec, verification, and algorithm work in replay.
"""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import time
from unittest.mock import patch

import check_live
import hybrid as b
import lifecycle as u


def capture():
    trace, outcome = [], {}
    class Record(b.Hybrid):
        def insert(self,t,p,raw,c=None):
            trace.append(('put',t,p,raw,c))
            return super().insert(t,p,raw,c)

        def keys(self,t):
            keys = list(super().keys(t))
            trace.append(('keys',t,keys))
            return iter(keys)

        def read(self,t,p):
            # Keep generator interleaving and exact requested prefixes.
            token = len(trace)
            trace.append(('start',token,t,p))
            try:
                for raw,ch in super().read(t,p):
                    trace.append(('next',token,bytes(raw),ch))
                    yield raw,ch
            finally:
                trace.append(('end',token))

        def __contains__(self,key):
            status = super().__contains__(key)
            trace.append(('contains',key,status))
            return status

        def add(self,key):
            trace.append(('add',key))
            super().add(key)

        def append_route(self,w,raw,c):
            trace.append(('route',w.logical,raw,c))
            super().append_route(w,raw,c)

        def stop(self,stage):
            trace.append(('stop',stage))
            super().stop(stage)

    @contextmanager
    def activate(mode,cap):
        with patch.object(b,'Hybrid',Record), b.activate(cap=cap) as stats:
            yield stats
        outcome.update(stats)
    with patch.object(check_live,'Disk',Record), patch.object(check_live,'Pages',b.Pages), \
            patch.object(check_live,'activate',activate):
        live = check_live.check('stream',2*b.MIB)
    live['route_hash'] = outcome['routes']['sha256']
    live['measurements_hash'] = outcome['gzip']['sha256']
    live['operations'] = dict(Counter(row[0] for row in trace))
    return live, trace


class IndexOnly:
    def __call__(self,data):
        pass


def counter():
    return {k:int(v) for k,v in (line.split(':') for line in Path('/proc/self/io').read_text().splitlines())}


def trial(name,limits,trace):
    stats, readers, w = Counter(), {}, IndexOnly()
    before = counter()
    t,c = time.perf_counter(),time.process_time()
    with TemporaryDirectory(dir=os.environ['URO4_SPILL_ROOT']) as d:
        s = u.Disk(d,stats,2*b.MIB) if limits is None else b.Hybrid(d,stats,2*b.MIB,**limits)
        try:
            for op,*args in trace:
                if op=='put':
                    s.insert(*args)
                elif op=='keys':
                    if list(s.keys(args[0])) != args[1]:
                        raise ValueError('key order')
                elif op=='start':
                    k,tbl,p = args
                    readers[k] = s.read(tbl,p)
                elif op=='next':
                    k,raw,ch = args
                    if next(readers[k]) != (raw,ch):
                        raise ValueError('unequal replay')
                elif op=='end':
                    readers.pop(args[0]).close()
                elif op=='contains':
                    if (args[0] in s) != args[1]:
                        raise ValueError('uniqueness')
                elif op=='add':
                    s.add(*args)
                elif op=='route':
                    w.logical,raw,ch = args
                    s.append_route(w,raw,ch)
                elif op=='stop':
                    if args[0]=='publish_routes' and limits is None:
                        s.db.commit()
                    s.stop(args[0])
                else:
                    raise ValueError('unknown operation')
            if readers:
                raise ValueError('orphan reader')
        finally:
            s.close()
    cpu,wall = time.process_time()-c,time.perf_counter()-t
    delta = {k:v-before[k] for k,v in counter().items()}
    fields = ('db_bytes','proposal_alias_bytes','hot_peak_payload','meta_peak_payload',
              'cold_requested','log_pread_bytes','read_cache_peak_blocks','block_reads','direct_reads')
    return dict(arm=name,wall_ms=round(1000*wall,3),cpu_ms=round(1000*cpu,3),io=delta,
                state={k:stats[k] for k in fields if k in stats})


def main():
    if not __debug__:
        raise RuntimeError('verification assertions required')
    live,trace = capture()
    configs = {'U5':None,'B':{},'B-cold':dict(hot=0),'B-direct':dict(pages=0),
               'B-64k':dict(block=65536,pages=16)}
    order = list(configs) + list(reversed(configs))
    results = [trial(k,configs[k],trace) for k in order]
    print(json.dumps(dict(verification=live,scope='Generated 51-frame storage-only trace; not a video performance result',
                          processor=sorted(os.sched_getaffinity(0)),load=os.getloadavg(),
                          code_sha256=sha256(Path(b.__file__).read_bytes()).hexdigest(),
                          variants=configs,results=results),indent=2))


if __name__=='__main__':
    main()
