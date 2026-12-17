"""Isolated sealed-input spatial replay and DACF BGR drain. Never proof."""
from collections import Counter, defaultdict
from hashlib import sha256
import inspect
import json
from pathlib import Path
import sys
import time

from worker import bind
from trials import verify, NAMES


def spatial_fn(native, mode, stats=None):
    import paged
    import optimized_a
    from experiment import thin
    if sha256(Path(inspect.getfile(native)).read_bytes()).hexdigest()!=paged.SPA:
        raise ValueError('spatial source')
    src=inspect.getsource(native)
    if mode!='native':
        src=optimized_a.spatial_change(src,
            'photos = [cv2.cvtColor(f["rgb"], cv2.COLOR_BGR2YCrCb).astype(np.float32) / 255 for f in fs]',
            'photos = Photos(fs, pages)')
        # Replay A with the existing bounded photo transform cache.
        if mode=='thin':
            src=thin(src)
    from types import SimpleNamespace
    pages=SimpleNamespace(capacity=8,stats=Counter(),maximize=lambda *a: None)
    if stats is not None:
        before='                aligned = cv2.warpAffine'
        src=paged.change(src,before,'                at = tick()\n'+before)
        end='                if measure is not None:'
        src=paged.change(src,end,'                meters["difference_ns"] += tick()-at\n'+end)
        if mode!='thin':
            a=src.index('                candidates, state = regions(local, cfg)')
            b=src.index('    for rows in result.values():')
            src=(src[:a]+'                at = tick()\n                try:\n'
                 +''.join('    '+line for line in src[a:b].splitlines(True))
                 +'                finally:\n                    meters["derived_ns"] += tick()-at\n'+src[b:])
    g=dict(native.__globals__,pages=pages,Photos=paged.Photos,meters=stats,tick=time.perf_counter_ns)
    exec(compile(src,'<spatial replay>','exec'),g)
    return g[native.__name__]


def replay(windows,source,mode):
    from evidenweft_runtime.spatial import paired_endpoints, SpatialStudy
    from experiment import timed
    from if16_research import nominate
    from unittest.mock import patch
    from lifecycle import encode
    stats=Counter()
    fn=spatial_fn(paired_endpoints,mode,stats)
    h=sha256()
    start=time.perf_counter_ns()
    with patch.object(nominate,'register',timed(stats,'registration',nominate.register)):
        for fs in windows.values():
            study=SpatialStudy(fs)
            _,trace=fn(fs,source,measure=timed(stats,'study',study))
            pairs=sorted({tuple(r['pts']) for r in trace})
            stats['pairs']+=len(pairs)
            stats['C']+=len(study.arms['C'])
            at=time.perf_counter_ns()
            h.update(encode([pairs,study.operations,study.unknown,study.arms]))
            stats['serialize_ns']+=time.perf_counter_ns()-at
    stats['wall_ns']=time.perf_counter_ns()-start
    return dict(mode=mode,seal=h.hexdigest(),**stats)


def run(src,case):
    import cv2
    from evidenweft_runtime import relations as r
    from p1.core import quality
    from study import wire,cost,delta
    source,clock=r.probe_source(src)
    size=(320,max(8,round(source['height']*320/source['width'])))
    h=sha256(wire([source,clock]))
    windows=defaultdict(list)
    total=0
    start=cost()
    for i,(row,image) in enumerate(zip(clock,r.raster_stream(src,size,len(clock)),strict=True)):
        if i!=row['frame']:
            raise ValueError('clock')
        total+=image.nbytes
        if case=='644':
            continue
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        gray.flags.writeable=False
        h.update(image)
        h.update(gray)
        windows[int(row['seconds']//30)].append(dict(
            pts=row['pts'],source_frame=i,t=row['seconds'],time_base=source['time_base'],
            rgb=image,gray=gray,frame_id=r.frame_id(source['sha256'],i,row['pts'],source['time_base']),
            native_size=[source['width'],source['height']],**quality(gray)))
    result=dict(input=source['sha256'],frames=len(clock),bgr_bytes=total,preparation=delta(start))
    if case=='644':
        return dict(**result,diagnostic='drain only, no DACF edges')
    rows=[replay(windows,source,m) for m in ['native','A','thin','thin','A','native']]
    if len({x['seal'] for x in rows})!=1:
        raise ValueError('spatial mismatch')
    return dict(**result,binding=h.hexdigest(),windows=len(windows),rows=rows)


if __name__=='__main__':
    bind()
    root,case=sys.argv[1:]
    if case=='control':
        src=Path(root)/'control.mkv'
    elif case in ('298','644'):
        src=Path(root)/(NAMES[case]+'.mp4')
        if verify(src,case)!='matched':
            raise ValueError('BLOCKED')
    else:
        raise ValueError('unsupported stage')
    print(json.dumps(run(src,case),indent=2))
