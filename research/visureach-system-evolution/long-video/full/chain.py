"""Fixed-call Q6 whole-frame integration + fresh original and independent proof."""
import gzip, json, os, subprocess, sys, tempfile
from pathlib import Path
from hashlib import sha256,file_digest
from study import V, U, wire,run,save,cost,delta
from integrated_pair import ResearchCheckpoint, LazyCheckpoint, Limits, trace, source_digest, ask, STOP

def integrated(path,mode,digest,n,ordinal,pts,base,oracle,bounds):
    src=Path(path)
    assert mode in ('separate','lease')
    lease=mode=='lease'
    sid='fixed-long-video-v1'
    grant=dict(task_id=sid,source=source_digest(src),scope='whole:stream0:v1')
    assert grant['source']==digest
    ref=dict(call_id='c1',id=str(ordinal))
    req=[ask('grid',1,method='predeclared'),ask('full',8),ask('dacf'),
         ask('fine',32,bounds_pts=bounds[0],roi=[0,0,160,120]),
         ask('relations'),ask('fine',32,bounds_pts=bounds[1],roi=[144,40,168,136]),
         dict(inspect=[ref],gap='Exact original',expect='Independent proof'),
         dict(disclose=dict(images=[ref])),STOP]
    cls=ResearchCheckpoint if lease else LazyCheckpoint
    opts=dict(raster_cap=128<<20) if lease else {}
    stages=[]
    def meter(fn,name):
        def measured(*args,**kw):
            label=name or args[0]['algorithm']
            Path('stage').write_text(label)
            t=cost()
            try:return fn(*args,**kw)
            finally:
                stages.append(dict(label=label,**delta(t)))
                Path('stages.json').write_bytes(wire(stages))
        return measured
    with cls(src,grant,allowed_root=src.parent,ew_root=os.environ['Q5_EW'],enable=[
            'grid','full','dacf','fine','relations'],addresses=[ordinal],lazy=True,
            share=lease,key_hint=True,**opts) as cp:
        cp._dispatch=meter(cp._dispatch,None)
        cp.live.verify=meter(cp.live.verify,'original+verify')
        report=cp.run('Retrieve the predeclared source frame for independent review',trace(req),mode='regression',
                      limits=Limits(observations=1,context_images=1,context_bytes=2<<20))
        h=report['view']['history']
        assert len(h)==6 and all(not k['error'] for k in h) and report['reason']==STOP['reason'],report['decisions']
        assert report['status']=='UNKNOWN' and report['budgets']['context']['images']==cp.stats()['mcp']['originals']==1
        proof,=h[0]['receipts']
        assert all(not k['receipts'] for k in h[1:])
        assert (proof['source'],proof['stream'],proof['ordinal'],proof['pts'],proof['time_base'],proof['sha256_rgb'],proof['semantic_support'])==(
                digest,0,ordinal,pts,base,oracle,'requires_independent_review')
        proof={k:v for k,v in proof.items() if k!='reference'}
        files={'full':('catalog.json','receipt.json','wave.json'),'dacf':('scan.json','gap.json'),
               'relations':('routes.json','relations-receipt.json','measurements.json.gz'),'fine':('catalog.json',)}
        checks={}; local=[]
        for k in h:
            result=k['result']; name=k['request']['algorithm']; cid=k['request']['call_id']
            if name=='fine':
                sc=result['receipt']['stage_counts']
                support=result['receipt']['coverage']['support_pts']
                local.append(dict(frames=len(support),first=support[0],last=support[-1],
                    dimensions=sc['dimension_windows_computed'],emitted=sc.pop('raster_emitted_by_decoder')))
            if name=='dacf':assert result['plan']['advisory_only'] and not result['candidates']
            checks[cid]=sha256(wire(result)).hexdigest()
            for f in files.get(name,()):
                raw=cp.artifact(cid,f)
                doc=json.loads(gzip.decompress(raw) if f.endswith('.gz') else raw)
                if f in ('receipt.json','scan.json'):doc.pop('seconds',None)
                raw=wire(doc).replace(str(cp.measures.folder).encode(),b'<task>').replace(str(src.parent).encode(),b'<source>')
                checks[cid+'/'+f]=sha256(raw).hexdigest()
        assert cp.metrics['relation_frames']==cp.metrics['dacf_frames']==cp.metrics['full_frames']==n
        assert cp.metrics['dacf_edges']==n-1 and cp.plan.metrics['frames']==n
        metrics=dict(cp.metrics)
        routes=h[4]['result']['receipt']
        details=dict(dimensions=h[1]['result']['dimensions'],nominations=h[1]['result']['nomination_counts'],
                     relation_rows=routes.get('rows'),spatial=routes.get('spatial_records'),plans=routes.get('plans'),
                     inapplicable_links=h[2]['result']['plan']['inapplicable_links'])
    mcp=cp.live.stats()
    att,=cp.live.attest
    assert att['rgb']==oracle and att['pts']==pts and len(mcp['decoded'])>=2
    assert mcp['decoded'][-1]['seconds'] is None and mcp['decoded'][-1]['encoded']==1
    assert mcp['index_starts']==0 and mcp['starts'].count('imported_clock')==int(lease)
    assert not cp.plan.store.payload and cp.plan.store.closed
    reuse={}
    if lease:
        assert not cp.raster_store.payload and not cp.raster_store.pins and cp.raster_store.closed
        reuse=dict(physical=dict(cp.physical),by_call=cp.by_call)
    return dict(verification=proof,attestation=att,mcp=mcp,reuse=reuse,clock=cp.plan.metrics,
                stages=stages,local=local,measurement=metrics,checks=checks,
                semantic_status=report['status'],normalized=sha256(wire([checks,proof,att])).hexdigest(),
                bounds=bounds,details=details)
def fixture(path,n):
    import numpy as np
    rng=np.random.default_rng(10)
    a,b=rng.integers(30,240,(2,26,26,3),dtype=np.uint8)
    canvas=rng.integers(12,30,(192,320,3),dtype=np.uint8)
    clips=[]
    for i in range(n):
        shift=round(64*min(i,n-1-i)/(n-1))
        frame=canvas.copy()
        frame[65:91,80+shift:106+shift]=a
        frame[74:100,181-shift:207-shift]=b
        frame[:4,i%320]=255
        clips.append(frame.tobytes())
    subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-s','320x192','-pix_fmt','rgb24',
                   '-r','2/7','-i','-','-c:v','ffv1','-threads','1','-fflags','+bitexact',path],
                   input=b''.join(clips),check=True)
    return path
def prepare(src):
    with src.open('rb') as f:digest=file_digest(f,'sha256').hexdigest()
    if src.suffix=='.mp4':
        assert json.loads((U/'academic/videomme_media_hashes.json').read_bytes())['sha256'][src.stem]==digest
    d=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_entries',
        'stream=width,height,time_base:frame=pts,pts_time','-of','json',src]))
    frames=d['frames']; n=len(frames); idx=n//2+1; s,=d['streams']
    raw=subprocess.check_output(['ffmpeg','-v','error','-noautorotate','-i',src,'-map','0:v:0',
                '-vf',f'select=eq(n\\,{idx})','-frames:v','1','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'])
    assert len(raw)==s['width']*s['height']*3
    def near(t):
        return min(frames,key=lambda f:abs(float(f['pts_time'])-t))['pts']
    return dict(path=str(src),digest=digest,n=n,ordinal=idx,pts=frames[idx]['pts'],base=s['time_base'],
                oracle=sha256(raw).hexdigest(),bounds=[[near(0),near(35)],[near(32),near(52)]])
if __name__=='__main__':
    out,*inputs=sys.argv[1:]
    for name in inputs:
        with tempfile.TemporaryDirectory() as folder:
            path=fixture(Path(folder)/('control'+name+'.mkv'),int(name)) if name.isdigit() else Path(name).resolve()
            packet=prepare(path)
            common=None
            for i,m in enumerate(['separate','lease','lease','separate']):
                r=run(dict(mode=m,**packet),90)
                save(out,dict(order=i,**r))
                if r['status']!='complete':break
                if not common:common=r['normalized']
                assert common==r['normalized'],r['checks']
