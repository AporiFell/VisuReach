"""Research end-to-end mechanism controls, NOT a natural long-video acceptance."""
from contextlib import nullcontext
from gzip import decompress
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
VSE=HERE.parents[1]
sys.path[:0]=[str(HERE.parent/'streaming'),str(HERE.parent/'relations'),
          str(VSE/'aks-l-qcsf6'),str(VSE/'aks-l-qcsf5'/'bench'),str(VSE/'long-video'/'full')]
from group import native_batch, observe_group, route
from checkpoint_dacf import install_streaming_dacf
from checkpoint import Limits,trace
from test_checkpoint import ask,STOP
from process_meter import launch
from seek.bench import oracle
from bursts import render

IDS=[0,18,33,50]

def canon(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':')).encode()

def worker(path,source,method,spill,page=False):
    p=Path(path); mode=method if method in {'stock','forward','grouped'} else None
    assert mode
    grant=dict(task_id='uro04-fixed-observer',source=source,scope='whole:stream0:v1')
    seq=[ask('grid',len(IDS),method='predeclared'),ask('full',8),ask('dacf'),
         ask('relations',channel='E'),ask('fine',8,bounds_pts=[0,3400],roi=[0,0,160,120]),STOP]
    stage={}
    with native_batch(mode),route.LazyCheckpoint(p,grant,allowed_root=p.parent,
           ew_root=os.environ['Q5_EW'],enable=['grid','full','dacf','relations','fine'],
           addresses=IDS,lazy=True,share=True,key_hint=True) as cp:
        if page:
            from paged import installed
            previous=cp._dispatch
            def dispatch(req):
                if req['algorithm']!='relations': return previous(req)
                cp.measures._bind()
                with installed(cp.measures.ew,stage,capacity=8,progress=Path(spill)/'joint.pages.json',spool_root=spill):
                    return previous(req)
            cp._dispatch=dispatch
        manager=install_streaming_dacf(cp,spill) if mode!='stock' else nullcontext(cp)
        with manager:
            r=cp.run('Fixed analysis and exact observation, no semantic claim',trace(seq),mode='regression',
                   limits=Limits(observations=4,context_images=4,context_bytes=8<<20))
        h=r['view']['history']
        assert r['reason']==STOP['reason'] and len(h)==5 and all(not x['error'] for x in h),r['decisions']
        assert all(not row['receipts'] for row in h)
        plans=h[0]['result']
        out=observe_group(cp,plans,original_slots=4,context_images=4,context_bytes=8<<20)
        assert [x['source_frame'] for x in out['images']]==IDS and out['proof_count']==4
        assert cp.metrics['full_frames']==cp.metrics['relation_frames']==cp.metrics['dacf_frames']==51
        assert cp.metrics['dacf_edges']==50 and cp.metrics['evolution_records']==52
        paired={}
        paths={'full':['catalog.json','receipt.json','wave.json'],'dacf':['scan.json','gap.json'],
               'relations':['routes.json','relations-receipt.json','measurements.json.gz'],'fine':['catalog.json']}
        for line in h:
            result=line['result']; req=line['request']; cid=req['call_id']
            if req['algorithm']=='fine':
                assert result['receipt']['coverage']['ranking_scope']=='roi_local'
            paired[cid]=sha256(canon(result)).hexdigest()
            for fn in paths.get(req['algorithm'],[]):
                buf=cp.artifact(cid,fn)
                obj=json.loads(decompress(buf) if fn.endswith('.gz') else buf)
                if fn in {'receipt.json','scan.json'}:
                    obj.pop('seconds',None)
                body=canon(obj).replace(str(cp.measures.folder).encode(),b'<host>').replace(str(p.parent).encode(),b'<source>')
                paired[cid+'/'+fn]=sha256(body).hexdigest()
        assert cp._valid(grant)
        metrics=dict(cp.metrics)
    native=cp.live.stats()
    assert native['starts'].count('imported_clock')==1 and native['index_starts']==0
    assert len(native['decoded'])==len(out['delivery'])+len(out['independent'])
    assert sum(a['encoded'] for a in out['independent'])==4
    assert len(out['independent'])==(4 if mode=='stock' else (1 if mode=='forward' else 3))
    return {'mode':method,'paged':page,'source_sha256':source,'clock':cp.plan.metrics,
            'mcp':native,'out':out,'images':out['images'],'measurement':metrics,'paged_stats':stage,
            'normalized':sha256(canon([paired,out['images']])).hexdigest(),'checked':paired,
            'course':'generated sparse-time bursts, not natural or dense long-video throughput'}

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--suite',action='store_true')
    p.add_argument('--disk',type=Path);p.add_argument('--out',type=Path);p.add_argument('--page',action='store_true')
    p.add_argument('--mode',choices=['forward','grouped'],default='grouped');a=p.parse_args()
    if not a.suite:
        print(json.dumps(worker(**json.load(sys.stdin))));return
    result=dict(state='incomplete',external_oracle=False,rows=[])
    with TemporaryDirectory(dir=a.disk) as t:
        clip=Path(t)/'generated-control.mkv'
        packet=render(clip,180)
        scheduled=[('stock',False),(a.mode,a.page),(a.mode,a.page),('stock',False)]
        for order,(mode,pg) in enumerate(scheduled):
            r=launch(HERE/'integrated.py',dict(path=str(clip),source=packet['digest'],method=mode,
                        spill=str(a.disk),page=pg))
            result['rows'].append(r|dict(order=order))
            assert len({x['normalized'] for x in result['rows']})==1
            a.out.write_text(json.dumps(result,indent=2)+'\n')
            print(order,mode,r['cost']['wall_ns']/1e9,len(r['out']['independent']),flush=True)
        oracle(clip,IDS,result['rows'])
    result.update(state='complete',external_oracle=True)
    a.out.write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':
    main()
