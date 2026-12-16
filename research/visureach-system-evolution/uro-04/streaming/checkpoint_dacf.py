"""Research-only, reversible Q6 DACF stage substitution.
Pixel state is bounded. Stock gap planner and full clock/manifest metadata remain
potentially O(N); do not use this stage as proof that the whole host is bounded.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter

HERE=Path(__file__).resolve().parent
VSE=HERE.parents[1]
sys.path.insert(0,str(VSE/'aks-l-qcsf6'))
from measurements import decode_query, require, external_lock
from dacf_stream import Edges,scan,write_equivalent_scan,digest,signature

@contextmanager
def install_streaming_dacf(cp,spill_root):
    """Patch only the active trusted CP's exact DACF method; other ops stock."""
    if not cp.active or cp.parallel_safe or cp.measures is None or cp.measures.scan is not None:
        raise ValueError('need fresh authorized checkpoint')
    m=cp.measures
    old=m._measure
    spill_root=Path(spill_root).resolve(strict=True)
    def use(req):
        if req['algorithm']!='dacf':
            return old(req)
        require(cp._valid(req),'revoked')
        decode_query(req,set())
        directory,doc=m._full(req['call_id'])
        m._bind_artifacts(req,directory)
        if m.scan is None:
            info,rows=m._clock()
            require(info['time_base']==doc['time_base'] and
                    [r['pts'] for r in rows]==[r['pts'] for r in doc['pool']],'clock disagreement')
            w=320;h=max(8,round(w*info['height']/info['width']))
            s=signature(m.source); t=perf_counter()
            require(digest(m.source)==m.sha and cp._valid(req),'wrong source revision')
            temp=cp.stack.enter_context(tempfile.TemporaryDirectory(dir=spill_root,prefix='uro04-dacf-'))
            source=Path(temp)
            # Preserve native EW selection/scaling. In the standalone scale
            # study a separate exact FFmpeg showinfo PTS oracle is enabled;
            # this runtime adapter relies on the already authorized native
            # map and passthrough decoder order as stock low_level_scan does.
            stats=scan(iter(rows),m.ew.raster_stream(m.source,(w,h),len(rows)),(w,h),source)
            require(stats['raster_count']==len(rows) and stats['edges']==len(rows)-1 and
                    signature(m.source)==s and digest(m.source)==m.sha and cp._valid(req),'DACF source changed')
            write_equivalent_scan(directory/'scan.json',source,stats,perf_counter()-t)
            m.scan=dict(edges=Edges(source/'edges.jsonl'),analysis_size=[w,h],raster_count=stats['raster_count'])
            m.m.update(dacf_frames=len(rows),dacf_edges=len(rows)-1,
                       dacf_pixel_bound_bytes=stats['owned_payload_bound_bytes'],
                       dacf_receipt_spool_bytes=stats['receipt_spool_bytes'],
                       dacf_scan_json_bytes=(directory/'scan.json').stat().st_size)
        else:
            m.m['dacf_hits']+=1
        plan=m.ew.plan_dacf_gap(doc,m.scan)
        require(cp._valid(req),'revoked before handoff')
        (directory/'gap.json').write_text(json.dumps(plan,allow_nan=False))
        return dict(status='UNKNOWN',time_base=doc['time_base'],stream=0,
                    full_frames=len(doc['pool']),sampling=doc['sampling'],candidates=[],plan=plan)
    with external_lock:
        m._measure=use
        try: yield cp
        finally: m._measure=old
