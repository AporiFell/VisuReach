"""Offline verification of pilot receipts only. No product or media invocations."""
from pathlib import Path
from statistics import median,stdev
from math import log,ceil
from hashlib import sha256
import json
import sys

if not __debug__:
    raise RuntimeError("Enable assertions")
base=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/'receipts'
def read(f):
    return json.loads((base/f).read_text())

env=read('environment.json')
lock=env['frozen']
rows=list(map(json.loads,(base/'pilot.jsonl').read_text().splitlines()))
assert len(rows)==60
assert len(env['files'])==lock['archive']['files']==216
assert lock==json.loads((Path(__file__).resolve().parents[4]/'research/mie-01/phase-06/lock.json').read_text())
metrics={}
frame_hash={}
schemas=[]
for host in ('mcp','dsh'):
    schema=read(host+'-schemas.json')
    schemas.append({k:schema[k] for k in ('video_open','video_text_search','observation_goal','delivery_request')})
    schema_sha=sha256(json.dumps(schema,sort_keys=True).encode()).hexdigest()
    samples={}
    for event in ['fresh','restart','revision','seed','update']:
        group=[r for r in rows if r['host']==host and r['event']==event]
        assert [r['block'] for r in group]==list(range(6))
        for r in group:
            assert r['status']=='ok' and r['exit']==0 and r['samples']>0
            assert r['reused_binding']==(event=='restart')
            assert r['schema_sha']==schema_sha or event=='seed'
            assert ''.join(x['label'] for x in r['rows'])==dict(fresh='AABA',seed='').get(event,'A')
            for x in r['rows']:
                assert 0<x['first_ns']<x['complete_ns']
                u=x['receipt']
                item=lock['items'][x['label']]
                assert u['source']==(env['revision'] if event=='revision' else lock['source'])
                assert [u[k] for k in ('pts','cue','rgb')]==[item[k] for k in ('pts','cue','rgb')]
                assert u['time_base']=='1/1000' and u['stream_pair']==[0,3] and u['offset']==5
                assert u['reference_types']==['track_metadata','subtitle','original']
                assert len(set(u['reference_digests']))==3
                assert frame_hash.setdefault(x['label'],u['png'])==u['png']
        if event=='seed':
            continue
        for i,label in enumerate(['cold','hot','adjacent','return'] if event=='fresh' else [event]):
            out={}
            for field in ('first','complete'):
                a=[r['rows'][i][field+'_ns']/1e6 for r in group]
                out[field+'_ms']=dict(p50=round(median(a),3),p95_observed=round(max(a),3),
                                      median_range=[round(min(a),3),round(max(a),3)])
                if field=='complete':
                    sigma=stdev(map(log,a))
                    out['log_sd']=round(sigma,5)
                    out['planning_n']=ceil(2*((1.644854+.841621)*sigma/log(.90/.85))**2)
            samples[label]=out
        samples[event+'_resource_medians']={**{k:median(r[k] for r in group) for k in
            ['cpu_us','rss_peak_B','sequence_ns','shutdown_ns','process_ns','inblock','oublock']},
            **{k:median(r['proc_io'][k] for r in group) for k in group[0]['proc_io']},
            **{k+'_'+f:median(r[k][f] for r in group) for k in ['cache','host_files'] for f in ['logical','allocated']}}
    metrics[host]=samples
assert schemas[0]==schemas[1]
print(json.dumps(dict(metrics=metrics,deliveries=sum(len(r['rows']) for r in rows),frame_png=frame_hash,
                      process_count=len(rows),nonzero_proc_storage_reads=sum(r['proc_io']['read_bytes']>0 for r in rows),
                      timed_failures=0,paired_candidate_CI=None),indent=2,sort_keys=True))
