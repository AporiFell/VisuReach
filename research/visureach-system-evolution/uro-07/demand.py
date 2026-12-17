"""Separate measurement-only request. No use in the complete-request arm."""
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
from worker import bind


@dataclass(frozen=True)
class Query:
    source_sha256: str
    stream: int
    time_base: str
    start_pts: int
    end_pts: int
    channel: str


def project(doc,q):
    lo,hi=q.start_pts,q.end_pts
    if q.channel=='E':
        # Preserve native order within each pane, chains before extensions.
        return [(pane,kind,row) for pane,group in doc['evolution'].items()
                for kind in ('chains','extended') for row in group[kind]
                if row['pts'][0]<=hi and row['pts'][-1]>=lo]
    out=[]
    for x in doc['comparisons']:
        if x['pts'][0]>hi or x['pts'][-1]<lo:
            continue
        if q.channel=='R0' and 'near' not in x['modes']:
            continue
        data=x['R0'] if q.channel=='R0' else x['arms'][q.channel]
        out.append([x['root'],x['pts'],x['frame_indices'],data])
    return out


def resolve(q,source,clock,execute):
    if ((q.source_sha256,q.stream,q.time_base)!=(source['sha256'],0,source['time_base'])
            or q.channel not in ('R0','R1','R3','R4','E')
            or any(type(x)!=int for x in (q.start_pts,q.end_pts)) or q.start_pts>q.end_pts):
        raise ValueError('unsupported request or source')
    # R0 and local group decisions consume only that ordered endpoint pair.
    # No E is inferred from local rows. Never truncate E history.
    if q.channel=='E':
        doc=execute()
        status='full fallback: global E dependencies'
    else:
        doc=execute(enabled=(q.channel,),source_binding=(source,clock),
                    bounds_pts=[q.start_pts,q.end_pts])
        status='outside requested channel and interval: UNKNOWN/uncomputed'
    return project(doc,q),status


def control(path):
    import measurements
    from evidenweft_runtime import relations as rel, index_full_source
    from lifecycle import encode
    source,clock=rel.probe_source(path)
    if len(clock)!=51:
        raise ValueError('control only')
    with tempfile.TemporaryDirectory() as d:
        runtime=measurements.tree()
        index_full_source(path,d,runtime_root=runtime)
        receipts=[]
        def execute(**kw):
            receipt=rel.compute_relations(path,d,runtime_root=runtime,**kw)
            receipts.append({k:receipt[k] for k in ['unique_comparison_roots','raster_count','evolution_records']})
            return json.loads(gzip.decompress((Path(d)/'measurements.json.gz').read_bytes()))
        full=execute()
        print(json.dumps(dict(full=receipts[0])))
        for channel in ('R0','R1','R3','R4','E'):
            q=Query(source['sha256'],0,source['time_base'],clock[4]['pts'],clock[11]['pts'],channel)
            got,status=resolve(q,source,clock,execute)
            ref=project(full,q)
            if not ref or encode(got)!=encode(ref):
                raise ValueError(f'{channel} empty or mismatch')
            print(json.dumps(dict(channel=channel,closure=status,rows=len(got),
                                  digest=sha256(encode(got)).hexdigest(),**receipts[-1])))


if __name__=='__main__':
    bind()
    control(Path(sys.argv[1])/'control.mkv')
