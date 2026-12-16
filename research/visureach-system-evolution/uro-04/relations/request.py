"""URO-04 Q6 fixed whole request: window-store is the only change between A arms."""
from pathlib import Path
import sys, tempfile, os, json, gzip
from hashlib import sha256
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'long-video/full'))
from study import wire, cost, delta, save
from chain import prepare, LazyCheckpoint, Limits, trace, source_digest, ask, STOP
from bursts import render

def integrated(path,mode,digest,n,ordinal,pts,base,oracle,bounds):
    src=Path(path)
    assert mode in ('resident','window','window-native-hash')
    sid='fixed-uro4-v1'
    grant=dict(task_id=sid,source=source_digest(src),scope='whole:stream0:v1')
    assert grant['source']==digest
    ref=dict(call_id='c1',id=str(ordinal))
    req=[ask('grid',1,method='predeclared'),ask('full',8),ask('dacf'),ask('relations'),
         ask('fine',32,bounds_pts=bounds[0],roi=[0,0,160,120]),
         ask('fine',32,bounds_pts=bounds[1],roi=[144,40,168,136]),
         dict(inspect=[ref],gap='Exact original',expect='Independent proof'),
         dict(disclose=dict(images=[ref])),STOP]
    stages=[]
    stats={}
    def meter(fn,name):
        def measured(*args,**kw):
            label=name or args[0]['algorithm']
            Path('stage').write_text(label)
            t=cost()
            if label=='relations' and mode!='resident':
                from paged import installed
                with installed(cp.measures.ew, stats, capacity=8, progress=Path('pages.json'),
                               spool_root=os.environ.get('URO4_SPILL_ROOT')):
                    answer=fn(*args,**kw)
            else:
                answer=fn(*args,**kw)
            stages.append(dict(label=label,**delta(t)))
            Path('stages.tmp').write_bytes(wire(stages))
            Path('stages.tmp').replace('stages.json')
            return answer
        return measured
    with LazyCheckpoint(src,grant,allowed_root=src.parent,ew_root=os.environ['Q5_EW'],enable=[
            'grid','full','dacf','fine','relations'],addresses=[ordinal],lazy=True,
            share=True,key_hint=True) as cp:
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
        native_hash = mode=='window-native-hash'
        if native_hash:
            Path('stage').write_text('audit')
            Path('checked.json').write_bytes(wire(proof))
        files={'full':('catalog.json','receipt.json','wave.json'),'dacf':('scan.json','gap.json'),
               'relations':('routes.json','relations-receipt.json','measurements.json.gz'),'fine':('catalog.json',)}
        checks={}; local=[]; evolution_crossings=0; native_files={}
        for k in h:
            result=k['result']; name=k['request']['algorithm']; cid=k['request']['call_id']
            if name=='fine':
                sc=result['receipt']['stage_counts']
                support=result['receipt']['coverage']['support_pts']
                local.append(dict(frames=len(support),first=support[0],last=support[-1],
                    dimensions=sc['dimension_windows_computed'],emitted=sc["raster_emitted_by_decoder"]))
            if name=='dacf':assert result['plan']['advisory_only'] and not result['candidates']
            checks[cid]=sha256(wire(result)).hexdigest()
            for f in files.get(name,()):
                raw=cp.artifact(cid,f)
                if native_hash:
                    native_files[cid+'/'+f]=dict(length=len(raw),sha256=sha256(raw).hexdigest())
                if native_hash and f in ('routes.json','measurements.json.gz'):
                    # Hash every byte of these native documents in writer order. No second graph.
                    import io
                    from hashlib import file_digest
                    if f.endswith('.gz'):
                        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                            checks[cid+'/'+f]=file_digest(stream,'sha256').hexdigest()
                    else:
                        checks[cid+'/'+f]=native_files[cid+'/'+f]['sha256']
                    del raw
                    continue
                doc=json.loads(gzip.decompress(raw) if f.endswith('.gz') else raw)
                if f in ('receipt.json','scan.json'):doc.pop('seconds',None)
                if f=='routes.json':
                    evolution_crossings=sum(len({int(fid.split(':')[1])//8 for fid in row['frame_ids']})>1
                                            for row in doc['evolution'])
                raw=wire(doc).replace(str(cp.measures.folder).encode(),b'<task>').replace(str(src.parent).encode(),b'<source>')
                checks[cid+'/'+f]=sha256(raw).hexdigest()
        assert cp.metrics['relation_frames']==cp.metrics['dacf_frames']==cp.metrics['full_frames']==n
        assert cp.metrics['dacf_edges']==n-1 and cp.plan.metrics['frames']==n
        metrics=dict(cp.metrics)
        routes=h[3]['result']['receipt']
        details=dict(evolution_across_eight=None if native_hash else evolution_crossings,dimensions=h[1]['result']['dimensions'],nominations=h[1]['result']['nomination_counts'],
                     relation_rows=routes.get('rows'),spatial=routes.get('spatial_records'),plans=routes.get('plans'),
                     inapplicable_links=h[2]['result']['plan']['inapplicable_links'])
    mcp=cp.live.stats()
    att,=cp.live.attest
    assert att['rgb']==oracle and att['pts']==pts and len(mcp['decoded'])>=2
    assert mcp['decoded'][-1]['seconds'] is None and mcp['decoded'][-1]['encoded']==1
    # The URO-03 clock lease expires after 300 s. A fresh full source
    # probe on expiration is REQUIRED, not an original-evidence failure.
    copied=mcp['starts'].count('imported_clock')
    probed=mcp['starts'].count('clock')
    clock_stats=dict(cp.plan.store.stats)
    assert mcp['index_starts']==0 and copied+probed==1
    if probed:
        assert clock_stats.get('expired')==1
    if native_hash:
        Path('audit-returned.json').write_bytes(wire(dict(verification=proof,attestation=att,
              mcp=mcp,clock_stats=clock_stats,native_files=native_files,checks=checks)))
    assert not cp.plan.store.payload and cp.plan.store.closed
    return dict(clock_reuse=clock_stats,native_files=native_files,verification=proof,attestation=att,mcp=mcp,pages=stats,clock=cp.plan.metrics,
                stages=stages,local=local,measurement=metrics,checks=checks,
                semantic_status=report['status'],normalized=sha256(wire([checks,proof,att])).hexdigest(),
                bounds=bounds,details=details)

if __name__=='__main__':
    from monitor import run
    out,scope,seconds,*options=sys.argv[1:]
    assert options in ([],['--native-hash'])
    with tempfile.TemporaryDirectory() as folder:
        if scope=='burst':
            packet=render(Path(folder)/'bursts180.mkv',180)
            modes=['resident','window','window','resident']
        else:
            packet=prepare(Path(scope).resolve())
            modes=['window-native-hash' if options else 'window']
        common=None
        for i,mode in enumerate(modes):
            r=run(dict(mode=mode,**packet),int(seconds))
            save(out,dict(order=i,input_sha=packet['digest'],expected_frames=packet['n'],**r))
            if r['status']!='complete':break
            if not common:common=r['normalized']
            assert common==r['normalized'],r['checks']
