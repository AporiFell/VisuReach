"""Whole frame controls, separated from full request timing."""
from hashlib import sha256
import inspect
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

from series8 import media
from worker import bind


def spatial(src,case):
    import stages
    import paged
    if sha256(Path(stages.__file__).read_bytes()).hexdigest()!='93848b5c7093163bc7740decde3e48aca58731f99df682627efe4a3d051c7eb9':
        raise ValueError('wrong spatial replay')
    factory=inspect.getsource(stages.spatial_fn)
    extra="""    if stats is not None and mode!='thin':
        src=paged.change(src,'                raw = ', '                start_raw = tick()\\n                raw = ')
        src=paged.change(src,'                local = ', '                meters["raw_ns"] += tick()-start_raw\\n                local = ')
        src=paged.change(src,'                    trace.append(\\n',
            '                    trace_at = tick()\\n                    trace.append(\\n')
        src=paged.change(src,'                    if not candidates:',
            '                    meters["detail_ns"] += tick()-trace_at\\n                    if not candidates:')
"""
    anchor="    g=dict(native.__globals__,"
    factory=paged.change(factory,anchor,extra+anchor)
    ns=dict(vars(stages))
    exec(compile(factory,'<U8 timing partitions>','exec'),ns)
    with patch.object(stages,'spatial_fn',ns['spatial_fn']):
        result=stages.run(src,case)
    for row in result['rows']:
        row['other_ns']=row['wall_ns']-sum(row.get(k+'_ns',0) for k in
            ('registration','difference','study','derived','serialize'))
        row['nomination_ns']=row.get('derived_ns',0)-row.get('detail_ns',0)
        if row['other_ns']<0 or row['nomination_ns']<0:
            raise ValueError('invalid partition')
    return result


def d1(src):
    import d1_pairs,measurements,windows
    from packet8 import compact
    args=SimpleNamespace(media=src,runtime=measurements.tree(),arm='joint')
    out=[]
    for slots,implementation in [(1,windows.ordered),(1,compact),(2,compact),(2,windows.ordered)]:
        with patch.object(d1_pairs,'activate',lambda mode:implementation(slots)):
            result=d1_pairs.run(args)
        out.append(result)
    if any(x['checks']!=out[0]['checks'] for x in out):
        raise ValueError('D1 mismatch')
    return out


def faults(src):
    import measurements,threading,evidenweft_runtime as ew,tempfile,psutil
    from packet8 import compact
    out=[]
    for config in (dict(rgb_limit=1),dict(result_limit=256)):
        with tempfile.TemporaryDirectory() as d, compact(2,**config) as stats:
            try:
                ew.index_full_source(src,d,runtime_root=measurements.tree())
            except MemoryError as exc:
                queue=stats['results']
                if (queue['active'] or queue['ready'] or queue['bytes'] or queue['joined']!=1
                        or any(t.name.startswith('ThreadPoolExecutor') for t in threading.enumerate())
                        or psutil.Process().children() or (Path(d)/'manifest.json').exists()):
                    raise RuntimeError('incomplete cleanup')
                out.append(dict(budget=config,reason=str(exc),queue=queue))
            else:
                raise ValueError('expected failure')
    return out


if __name__=='__main__':
    root,case,stage=sys.argv[1:]
    path,source_hash=media(Path(root),case)
    bind()
    if case=='644' and stage=='drain':
        from stages import run
        result=run(path,case)
    elif case in ('298','381','644','control') and stage=='prefix':
        import prefix
        if case=='644':
            raise ValueError('drain only')
        prefix.run(Path(root),case)
        sys.exit(0)
    elif case not in ('control','298'):
        raise ValueError('unsupported stage')
    elif stage=='spatial':
        result=spatial(path,case)
    elif stage=='d1':
        result=d1(path)
    elif stage=='faults' and case=='control':
        result=faults(path)
    else:
        raise ValueError('unknown stage')
    print(json.dumps(dict(case=case,input=source_hash,stage=stage,result=result)))
