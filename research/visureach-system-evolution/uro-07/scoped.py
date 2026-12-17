"""Independent scoped reference, full projection and research dispatch. No paged.install."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
import tempfile
import time

from worker import bind
from demand import Query, project, resolve


def first_success():
    from test_lifecycle import witness
    from evidenweft_runtime import relations as r
    rows=[witness(1,2,'approaching',0),witness(2,3,'separating',1),
          witness(3,4,'separating',0),witness(3,4,'approaching',8),
          witness(3,4,'direction_changed',2)]
    q=Query('x',0,'1/1',2,2,'E')
    out=[]
    for trial in (rows,rows[:3]+rows[3:][::-1]):
        def execute(**kw):
            assert not kw
            return dict(evolution=dict(R4=r.build_evolution(trial)))
        got,_=resolve(q,dict(sha256='x',time_base='1/1'),[],execute)
        winner,=[x['keys'][-1] for _,kind,x in got if kind=='extended']
        out.append(winner)
    if out!=[8,2]:
        raise ValueError('first success or crossing extension changed')
    return out


def control(src):
    import measurements,paged
    from evidenweft_runtime import relations as r,index_full_source
    from lifecycle import encode
    if sha256(Path(r.__file__).read_bytes()).hexdigest()!=paged.REL:
        raise ValueError('unreviewed scoped implementation')
    source,clock=r.probe_source(src)
    fixture=Path(__file__).resolve().parent.parent/'uro-04/relations/hash_check.json'
    if source['sha256']!=json.loads(fixture.read_bytes())['source_sha']:
        raise ValueError('control only')
    # Predetermine bounds. Include a cut strictly inside an adjacent interval,
    # a range without any source frame or crossing pair, and exact-clock bounds.
    cases=[('interval',800,2200,c) for c in ('R0','R1','R3','R4','E')]
    cases += [('between',901,902,c) for c in ('R0','R4','E')]
    cases += [('turn',1501,1502,'E')]
    cases += [('gap',9000,9100,c) for c in ('R4','E')]
    runtime=measurements.tree()
    with tempfile.TemporaryDirectory() as d:
        index_full_source(src,d,runtime_root=runtime)
        metrics=[]
        def execute(**kw):
            start=time.perf_counter_ns()
            receipt=r.compute_relations(src,d,runtime_root=runtime,**kw)
            metrics.append(dict(wall_ns=time.perf_counter_ns()-start,
                                emitted=receipt['raster_emitted_by_decoder'],
                                retained=receipt['raster_count'],
                                roots=receipt['unique_comparison_roots'],
                                E=receipt['evolution_records'],
                                tracking_pairs=receipt['stage_counts'].get('E_tracking_pair_calls',0),
                                intermediate_reuses=receipt['stage_counts'].get('E_intermediate_raster_reuses',0),
                                support=receipt.get('coverage',{}).get('support_pts',[])))
            return json.loads(gzip.decompress((Path(d)/'measurements.json.gz').read_bytes()))
        full=execute()
        print(json.dumps(dict(full=metrics[0],first_success=first_success())),flush=True)
        for label,lo,hi,ch in cases:
            q=Query(source['sha256'],0,source['time_base'],lo,hi,ch)
            expected=project(full,q)
            scoped=execute(source_binding=(source,clock),bounds_pts=[lo,hi],
                           enabled=(ch,),enabled_evolution_arms=('R3','R4') if ch=='E' else None)
            oracle=project(scoped,q)
            got,mode=resolve(q,source,clock,execute)
            digests=[sha256(encode(v)).hexdigest() for v in (expected,oracle,got)]
            m=metrics[-2]
            outside=0
            if ch=='E':
                for _,_,row in expected:
                    for a,b in zip(row['pts'],row['pts'][1:]):
                        for frame in clock:
                            p=frame['pts']
                            if a<p<b and not lo<=p<=hi:
                                if p not in m['support']:
                                    raise ValueError('lost intermediate witness')
                                outside+=1
            print(json.dumps(dict(label=label,bounds=[lo,hi],channel=ch,rows=len(expected),
                                  full_projection=digests[0],native_scoped=digests[1],dispatch=digests[2],
                                  outside_intermediates=outside,scoped=m,selected=metrics[-1],
                                  policy=mode,unrequested='UNKNOWN/uncomputed')),flush=True)
            if label=='turn' and (not expected or not outside):
                raise ValueError('missing out-of-request intermediate coverage')
            if len(set(digests))!=1 or (label=='gap' and expected) or (label=='interval' and not expected):
                raise ValueError('scoped differential mismatch')


if __name__=='__main__':
    bind()
    control(Path(sys.argv[1])/'control.mkv')
