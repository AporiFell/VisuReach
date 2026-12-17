"""Only loaded by worker.py, after a pinned whole-input storage arm."""
from collections import Counter
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import inspect
import time
from unittest.mock import patch

import cv2
import numpy as np
import lifecycle
import optimized_a
import paged


class PairLK:
    """One directed root, at most two calls. Retain both directions separately.

    Source and R0 run their own GFTT (different caps). Reuse LK only if
    *every* input point matches. All filtering/geometry is still executed.
    """
    def __init__(self, stats):
        self.stats = stats
        self.saved = []
        self.record = True

    def __getattr__(self, key):
        return getattr(cv2, key)

    def calcOpticalFlowPyrLK(self, a, b, points, dst, **kw):
        if (dst is not None or kw != dict(winSize=(15,15), maxLevel=2)
                or not points.flags.c_contiguous or points.dtype != np.float32):
            return cv2.calcOpticalFlowPyrLK(a,b,points,dst,**kw)
        key = (points.shape, points.strides, points.tobytes())
        if not self.record:
            for x,y,k,v in self.saved:
                if x is a and y is b and k == key:
                    self.stats['reuse_lk_calls'] += 1
                    return v
            self.stats['miss_lk_calls'] += 1
        value = cv2.calcOpticalFlowPyrLK(a,b,points,dst,**kw)
        if self.record and len(self.saved)<2:
            self.saved.append((a,b,key,value))
        return value


def thin(src):
    # This private call site consumes only study and the SET of PTS pairs.
    # Count once just after the time gate, even on either abstention.
    src = paged.change(src, '            row = {"pts": [fs[i]["pts"], fs[j]["pts"]], "roots": parents}',
                       '            trace.append({"pts": [fs[i]["pts"], fs[j]["pts"]]})')
    for state in ('quality','registration'):
        src = paged.change(src, '                trace.append(row | {"state": "'+state+'_abstention"})\n','')
    src = paged.change(src,'                raw = max3(np.abs(signed))\n','')
    end = '                candidates, state = regions(local, cfg)'
    if src.count(end) != 1:
        raise ValueError('unreviewed tail')
    return src[:src.index(end)]+'    return result, trace\n'


def resident_views():
    # A's producer is a newly read Python bytes object at each step.
    fn = optimized_a.Resident.ingest
    src = lifecycle.section(inspect.getsource(fn),'            data = image.tobytes()', "            self.stats['frames']",'''            if (not image.flags.c_contiguous or image.flags.writeable
                    or not isinstance(image.base.base, bytes) or len(image.base.base) != image.nbytes):
                raise ValueError('unreviewed raster ownership')
            gray.flags.writeable = False
            self.cache[len(self.hashes)] = (image, gray)
            h = sha256(image)
            h.update(gray)
            self.hashes.append(h.digest())
            self.stats.setdefault('copy_payload_avoided',0)
            self.stats['copy_payload_avoided'] += 2*self.stride
''')
    return lifecycle.construct(fn,src)


def timed(stats, key, fn):
    def run(*a,**kw):
        at=time.perf_counter_ns()
        try:
            return fn(*a,**kw)
        finally:
            stats[key+'_ns'] += time.perf_counter_ns()-at
            stats[key+'_n'] += 1
    return run


def adapt(settings, stats):
    build = paged.build
    env = build.__globals__
    change, rewrite, disk = env['change'], env['rewrite'], env['disk']
    diagnostic = 'profile' in settings
    digests = []
    stats['prefix'] = digests

    def transform(src,old,new):
        src = change(src,old,new)
        if old.startswith('photos = [') and 'spatial' in settings:
            src = thin(src)
        return src

    def edit(src,disk,mode,change):
        src = rewrite(src,disk,mode,change)
        if diagnostic:
            prep = timed(stats,'rank',disk.prep)
            def rank(groups):
                result=prep(groups)
                if disk.i<288:
                    # Binary score representation, order, ties and group ids.
                    ranking.append([(float(v).hex(),a['id'],b['id']) for v,a,b,*_ in result])
                return result
            ranking=[]
            disk.prep = rank
            disk.tail = timed(stats,'local',disk.tail)
            item = timed(stats,'write_root',disk.item)
            def seal(row):
                if disk.i<288:
                    digests.append(sha256(lifecycle.encode([ranking,row])).hexdigest())
                ranking.clear()
                item(row)
            disk.item = seal
            disk.domains.append = timed(stats,'write_C',disk.domains.append)
        return src

    def hooked(fn,expected,pages,extra=None):
        with patch.dict(env,change=transform,rewrite=edit):
            out = build(fn,expected,pages,extra)
        g=out.__globals__
        if expected == paged.SPA:
            if diagnostic:
                return timed(stats,'paired',out)
            return out
        if 'reuse' in settings:
            proxy=PairLK(stats)
            def clone(name,record):
                original=g[name]
                body=lifecycle.construct(original,inspect.getsource(original),cv2=proxy)
                def call(*a,**kw):
                    if record:
                        proxy.saved.clear()
                    proxy.record=record
                    return body(*a,**kw)
                return call
            g['source_tracks']=clone('source_tracks',True)
            g['fit_point_support']=clone('fit_point_support',False)
        if diagnostic:
            for name in ('source_tracks','fit_point_support','witness_pair','describe_groups',
                         'reference_model','comparison_plan'):
                g[name]=timed(stats,name,g[name])
            pages.read=timed(stats,'access',pages.read)
            study=g['SpatialStudy']
            class Meter(study):
                __call__=timed(stats,'study',study.__call__)
            g['SpatialStudy']=Meter
        return out
    return hooked


@contextmanager
def install(settings):
    import d1_fast
    opts=set(settings)
    if opts-{'one','two','spatial','views','reuse','profile'} or {'one','two'}<=opts:
        raise ValueError('unsupported arm')
    stats=Counter()
    with ExitStack() as stack:
        if 'views' in opts:
            if paged.Pages is not optimized_a.Resident:
                raise ValueError('views require A')
            stack.enter_context(patch.object(paged.Pages,'ingest',resident_views()))
        if opts & {'profile','spatial','reuse'}:
            stack.enter_context(patch.object(paged,'build',adapt(opts,stats)))
        if opts & {'one','two'}:
            from windows import ordered
            context=ordered(2 if 'two' in opts else 1)
        else:
            context=d1_fast.activate('joint')
        result=stack.enter_context(context)
        result['u7']=stats
        yield result
