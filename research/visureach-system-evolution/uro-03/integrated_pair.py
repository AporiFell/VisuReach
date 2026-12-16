"""Combine actual Q6 EW raster leases and lazy native original verification."""
import argparse
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
VSE=HERE.parent
sys.path.insert(0,str(VSE/'aks-l-qcsf6'))
sys.path.insert(0,str(VSE/'aks-l-qcsf5'/'bench'))
from artifacts.lease import ReuseCheckpoint
from seek.route import LazyCheckpoint
from checkpoint import Limits, trace, source_digest
from test_checkpoint import moving, ask, STOP
from process_meter import launch, wire

class ResearchCheckpoint(LazyCheckpoint, ReuseCheckpoint):
    """Cooperative research owner; physically separate typed stores and algorithm outputs."""

def worker(path, mode, expected_rgb):
    path=Path(path)
    shared = mode in {'clock','both'}
    raster = mode in {'raster','both'}
    route = ResearchCheckpoint if raster else LazyCheckpoint
    opts = dict(raster_cap=8<<20) if raster else {}
    ref=dict(call_id='c1',id='5')
    actions=[ask('grid',3,method='predeclared'),
             dict(inspect=[ref],gap='Retrieve exact original',expect='Independent verification'),
             ask('full',8),ask('dacf'),ask('fine',32,bounds_pts=[0,1000],roi=[0,0,160,120]),
             ask('relations'),ask('fine',32,bounds_pts=[800,2400],roi=[144,40,168,136]),
             dict(disclose=dict(images=[ref])),STOP]
    grant=dict(task_id='uro3-joint',source=source_digest(path),scope='whole:stream0:v1')
    with route(path,grant,allowed_root=path.parent,ew_root=os.environ['Q5_EW'],enable=[
            'grid','full','dacf','fine','relations'], addresses=[1,5,7], lazy=shared,
            share=shared, key_hint=shared, **opts) as cp:
        r=cp.run('Which facts are independently observed?',trace(actions),mode='regression',
                 limits=Limits(observations=1,context_images=1,context_bytes=2<<20))
        assert r['reason']==STOP['reason'] and r['status']=='UNKNOWN'
        history=r['view']['history']
        assert len(history)==6 and all(not h['error'] for h in history),r['decisions']
        proof,=history[0]['receipts']
        assert (proof['source'],proof['stream'],proof['ordinal'],proof['pts'],proof['time_base'],
                proof['sha256_rgb'],proof['semantic_support'])==(
            grant['source'],0,5,1000,'1/1000',expected_rgb,'requires_independent_review')
        assert r['budgets']['context']['images']==1 and cp.stats()['mcp']['originals']==1
        checks=[]
        roi_frames=roi_dimensions=roi_emitted=0
        byte_match={}
        files={'full':('catalog.json','receipt.json','wave.json'),
               'dacf':('scan.json','gap.json'),
               'relations':('routes.json','relations-receipt.json','measurements.json.gz'),
               'fine':('catalog.json',)}
        for h in history:
            result=h['result']; req=h['request']; name=req['algorithm']; cid=req['call_id']
            if name=='fine':
                sc=result['receipt']['stage_counts']
                roi_frames+=len(result['receipt']['coverage']['support_pts'])
                roi_dimensions+=sc['dimension_windows_computed']
                roi_emitted+=sc.pop('raster_emitted_by_decoder')
            for f in files.get(name,()):
                binary=cp.artifact(cid,f)
                data=json.loads(gzip.decompress(binary) if f.endswith('.gz') else binary)
                if f in {'scan.json','receipt.json'}:
                    data.pop('seconds',None)
                canonical=wire(data).replace(str(cp.measures.folder).encode(),b'<task>').replace(
                    str(path.parent).encode(),b'<source>')
                byte_match[cid+'/'+f]=sha256(canonical).hexdigest()
            checks.append(result)
        assert cp.metrics['relation_frames']==cp.metrics['dacf_frames']==cp.metrics['full_frames']==17
        assert history[4]['result']['receipt']['evolution_records']==28 and roi_frames==34 and roi_dimensions==6
        store=getattr(cp,'raster_store',getattr(cp,'store',None))
    proof={k:v for k,v in proof.items() if k!='reference'}
    mcp=cp.live.stats()
    verify,=cp.live.attest
    assert verify['rgb']==expected_rgb and verify['pts']==1000
    assert mcp['index_starts']==int(not shared)
    assert mcp['starts'].count('imported_clock')==int(shared)
    assert len(mcp['decoded'])==2, mcp
    raw=dict(physical=dict(cp.physical),cache=dict(store.stats),events=store.events) if raster else {}
    if raster:
        assert store.closed and not store.payload and not store.pins
        assert cp.physical['global_emitted']==17 and roi_emitted==17
    else:
        assert roi_emitted==34
    assert cp.plan.store.closed and cp.plan.store.payload==0
    return dict(mode=mode, source=grant['source'], verification=proof, mcp=mcp, clock=cp.plan.metrics,
                clock_cache=dict(cp.plan.store.stats), raster=raw,
                counts=dict(roi_support=roi_frames,roi_dimensions=roi_dimensions,roi_emitted=roi_emitted,
                            relation_frames=17,dacf_frames=17,full_frames=17,evolution_records=28,
                            independent_delivery=1,independent_verification=1,
                            analysis_plane_outputs=17+(17 if raster else 34)+roi_emitted),
                normalized_sha=sha256(wire([checks,byte_match,proof])).hexdigest())

def main():
    p=argparse.ArgumentParser(); p.add_argument('--suite',action='store_true');p.add_argument('--out',type=Path)
    a=p.parse_args()
    if not a.suite:
        print(json.dumps(worker(**json.load(sys.stdin))))
        return
    results=dict(baseline='960f806af62e8410dd8e60a48c29f384caa1001d',
                 description='Synthetic movement control, one verification per Q6 request; no model or QA',
                 rows=[])
    with tempfile.TemporaryDirectory() as d:
        path=moving(Path(d)/'movement.mkv')
        rgb=subprocess.check_output(['ffmpeg','-v','error','-noautorotate','-i',path,'-map','0:v:0',
                                     '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'])
        stride=320*192*3
        assert len(rgb)==17*stride
        expect=sha256(rgb[stride*5:stride*6]).hexdigest()
        modes=['baseline','both','raster','clock']
        for rep,order in [(0,modes),(1,list(reversed(modes)))]:
            for mode in order:
                row=launch(HERE/'integrated_pair.py',dict(path=str(path),mode=mode,expected_rgb=expect))
                results['rows'].append(dict(rep=rep,**row))
                assert len({r['normalized_sha'] for r in results['rows']})==1,mode
                a.out.write_text(json.dumps(results,indent=2)+'\n')
                print(rep,mode,row['cost']['wall_ns']/1e9,row['counts'],flush=True)

if __name__=='__main__':
    main()
