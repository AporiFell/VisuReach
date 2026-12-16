"""Accelerated lease-age control with real native probe and independent proof."""
from pathlib import Path
import json,subprocess,sys,tempfile,time
from group import native_batch,observe_group,route
from checkpoint import Limits,trace
from test_checkpoint import ask,STOP
from seek.bench import oracle
from live_mcp import source_digest

def execute(src,ids,expire):
    grant=dict(task_id='uro04-age-control',source=source_digest(src),scope='whole:stream0:v1')
    with native_batch('forward'),route.LazyCheckpoint(src,grant,allowed_root=src.parent,
             enable=['grid'],addresses=ids,lazy=True,share=True,key_hint=True) as cp:
        reply=cp.run('Known exact source addresses only',trace([ask('grid',len(ids),method='predeclared'),STOP]),
                     limits=Limits(observations=len(ids)),mode='regression')
        one,=reply['view']['history']
        assert not one['error'] and cp.plan.store.payload>0
        if expire:
            # Advance just this test store's clock. The default TTL is unchanged.
            # Virtual clock never grants a new scope or affects the source clock.
            later=time.monotonic_ns()+cp.plan.store.ttl_ns+1
            cp.plan.store._now=lambda:later
        out=observe_group(cp,one['result'],original_slots=len(ids),context_images=len(ids),context_bytes=4<<20)
        counts=dict(cp.plan.store.stats)
        assert out['proof_count']==len(ids)
        assert counts.get('expired',0)==int(expire)
        assert counts.get('hits',0)==int(not expire)
    native=cp.live.stats()
    assert native['starts'].count('imported_clock')==int(not expire)
    assert native['starts'].count('clock')==int(expire)
    assert cp.plan.store.closed
    return dict(expired_injected=expire,default_ttl_ns=cp.plan.store.ttl_ns,source_sha256=grant['source'],
                clock=cp.plan.metrics,cache=counts,mcp=native,images=out['images'],
                independent=out['independent'],proof_count=out['proof_count'])

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        src=Path(folder)/'control.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=96x64:r=10:d=3',
                        '-threads','1','-c:v','libx264','-video_track_timescale','1000','-pix_fmt','yuv420p',src],
                       check=True)
        ids=[1,15,28]
        rows=[execute(src,ids,x) for x in (False,True)]
        assert rows[0]['images']==rows[1]['images']
        oracle(src,ids,rows)
        print(json.dumps(dict(generated_mechanism_control=True,external_oracle=True,rows=rows),indent=2))
