"""Three-way differential. Exports counters and digests only."""
import gzip
import json
from pathlib import Path
import sys
import tempfile
import time
import resource

from closure import Grant, Task, Target, Query, bind, digest, project, wire

SCHEDULE = [(1501,1502,'E'),(800,2200,'E'),(0,3200,'E'),
            (3000,32200,'E'),(901,902,'E'),(9000,9100,'E'),
            (901,902,'R0'),(901,902,'R4'),(800,2200,'R4'),
            (800,2200,'R1'),(800,2200,'R3'),(9000,9100,'R4')]


def measure(fn):
    from study import cost,delta
    t=cost()
    value=fn()
    row=delta(t)
    row['process_hwm_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value,row


def control(path):
    bindings=bind()
    import measurements
    from evidenweft_runtime import relations as r,index_full_source
    src,clock=r.probe_source(path)
    fixture=Path(__file__).resolve().parent.parent/'uro-04/relations/hash_check.json'
    if src['sha256']!=json.loads(fixture.read_bytes())['source_sha']:
        raise ValueError('wrong control')
    grant=Grant('trajectory',src['sha256'],1)
    runtime=measurements.tree()
    with tempfile.TemporaryDirectory() as d:
        _,index_cost=measure(lambda:index_full_source(path,d,runtime_root=runtime))
        def native(**kw):
            receipt=r.compute_relations(path,d,runtime_root=runtime,**kw)
            data=json.loads(gzip.decompress((Path(d)/'measurements.json.gz').read_bytes()))
            return data,dict(emitted=receipt['raster_emitted_by_decoder'],retained=receipt['raster_count'],
                             published_roots=receipt['unique_comparison_roots'],E=receipt['evolution_records'],
                             witness_pairs=receipt['stage_counts'].get('E_tracking_pair_calls',0))
        (full,counts),cost=measure(native)
        task,setup=measure(lambda:Task(path,src,clock,grant,lambda:native()[0]))
        print(json.dumps(dict(input=src['sha256'],bindings=bindings,full=counts,full_cost=cost,
                              index=index_cost,task_setup=setup)),flush=True)
        for lo,hi,ch in SCHEDULE:
            q=Query(src['sha256'],0,src['time_base'],lo,hi,ch)
            ref,projection_cost=measure(lambda:project(full,q))
            (scoped,scounts),scost=measure(lambda:native(source_binding=(src,clock),
                enabled=(ch,),enabled_evolution_arms=('R3','R4') if ch=='E' else None,
                bounds_pts=[lo,hi]))
            scoped_output,scoped_projection=measure(lambda:project(scoped,q))
            (lazy,details),lcost=measure(lambda:task.evaluate(Target(q),grant))
            same=wire(ref)==wire(scoped_output)==wire(lazy)
            out=dict(bounds=[lo,hi],channel=ch,rows=len(ref),full_sha=digest(ref),
                     scoped_sha=digest(scoped_output),lazy_sha=digest(lazy),exact=same,
                     projection_cost=projection_cost,scoped_projection=scoped_projection,
                     scoped_cost=scost,scoped=scounts,lazy_cost=lcost,lazy=details)
            print(json.dumps(out,separators=(',',':')),flush=True)
            if not same:
                raise ValueError('differential mismatch')
        task.cancel()
        assert task.closed and not task.state and task.bytes==0


if __name__=='__main__':
    control(Path(sys.argv[1]).resolve()/'control.mkv')
