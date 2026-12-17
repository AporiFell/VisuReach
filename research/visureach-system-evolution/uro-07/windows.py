"""Bound result publication as well as input RGB, retaining U6 serial receipt handling."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import sys
from threading import Lock

import d1_ordered
import d1_fast

PIN='573f139e7620416660648e78d7fa68c1ddec27afc301ac4f92898f48111f3edf'


def charge(value):
    """Conservative queue accounting for the pinned result object graph."""
    import numpy as np
    visited=set()
    def visit(x):
        if id(x) in visited:
            return 0
        visited.add(id(x))
        size=sys.getsizeof(x)
        if isinstance(x,dict):
            return size+sum(visit(k)+visit(v) for k,v in x.items())
        if isinstance(x,(tuple,list,set)):
            return size+sum(map(visit,x))
        if isinstance(x,np.ndarray):
            if x.dtype.hasobject:
                raise TypeError('object array')
            return size+(visit(x.base) if x.base is not None else 0)
        if x is None or isinstance(x,(str,bytes,int,float,np.generic)):
            return size
        raise TypeError(type(x))
    return visit(value)


class Results:
    def __init__(self, workers, limit):
        if workers not in (1,2) or type(limit)!=int or limit<workers:
            raise ValueError('invalid result budget')
        self.lock=Lock()
        self.stats=Counter(slots=workers,limit=limit)
        self.per_slot=limit//workers

    def run(self,fn,*args):
        s=self.stats
        with self.lock:
            s['active']+=1
            s['active_peak']=max(s['active_peak'],s['active'])
        try:
            result=fn(*args)
            size=charge(result)
            if size>self.per_slot:
                raise MemoryError('native result exceeds reserved slot')
            with self.lock:
                s['ready']+=1
                s['bytes']+=size
                s['ready_peak']=max(s['ready_peak'],s['ready'])
                s['bytes_peak']=max(s['bytes_peak'],s['bytes'])
            return result,size
        finally:
            with self.lock:
                s['active']-=1

    def take(self,future):
        result,size=future.result()
        with self.lock:
            self.stats['ready']-=1
            self.stats['bytes']-=size
            self.stats['consumed']+=1
        return result


@contextmanager
def ordered(workers, rgb_limit=384<<20, result_limit=512<<20):
    queue=Results(workers,result_limit)
    class Pool(ThreadPoolExecutor):
        def submit(self,fn,*args):
            queue.stats['submitted']+=1
            return super().submit(queue.run,fn,*args)

        def __exit__(self,*exc):
            super().__exit__(*exc)
            queue.stats['joined']+=1
            queue.stats['discarded']+=queue.stats['ready']
            queue.stats['ready']=queue.stats['bytes']=0

    raw=Path(d1_ordered.__file__).read_bytes()
    if sha256(raw).hexdigest()!=PIN:
        raise ValueError('unexpected ordered adapter')
    # Keep all original EW/scan/nominator guards and serial PNG writer intact.
    src=d1_fast.change(raw.decode(),'from concurrent.futures import ThreadPoolExecutor','')
    src=d1_fast.change(src,'= future.result()','= queue.take(future)')
    src=d1_fast.change(src,'                        future.cancel()',
                       '''                        queue.stats['cancel_requests']+=1
                        queue.stats['cancelled']+=int(future.cancel())''')
    ns=dict(ThreadPoolExecutor=Pool,queue=queue)
    exec(compile(src,'<ordered U7>','exec'),ns)
    with ns['activate']('joint',workers=workers,rgb_limit=rgb_limit) as stats:
        stats['results']=queue.stats
        stats['rgb_limit']=rgb_limit
        yield stats
