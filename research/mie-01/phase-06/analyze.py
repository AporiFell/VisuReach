"""Replay independent evidence, key and byte checks, report paired decisions."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

if not __debug__:
    raise RuntimeError('Assertions required')
base = Path(__file__).resolve().parent
lock = json.loads((base/'lock.json').read_text())
events = ['cold','hot','other','return','parser','context']
labels = 'AABAAA'


def digest(obj):
    return sha256(json.dumps(obj,separators=(',',':')).encode()).hexdigest()


def validate(a):
    product = a['arm']=='npm'
    assert a['exit']==0 and a['status']=='ok' and a['samples']>0
    assert len(a['rows'])==(4 if product else 6)
    if product:
        assert a['capability']['server']['version']==lock['archive']['version']
    counters=Counter()
    resident={}
    for i,row in enumerate(a['rows']):
        assert row['event']==events[i] and row['label']==labels[i]
        assert 0 < row['first_ns'] < row['complete_ns']
    deliveries=[r['receipt'] for r in a['rows']]
    if not product:
        assert len(a['pair']['receipts'])==2
        deliveries+=a['pair']['receipts']
    for i,r in enumerate(deliveries):
        item=lock['items']['B' if i==2 else 'A']
        assert r['rgb']==item['rgb'] and r['pts']==item['pts']
        if product:
            assert r['source']==lock['source'] and r['cue']==item['cue']
            assert r['time_base']=='1/1000' and r['stream_pair']==[0,3] and r['offset']==5
            assert r['reference_types']==['track_metadata','subtitle','original']
            assert len(set(r['reference_digests']))==3
            continue
        assert r['subscriber']==i and r['status']=='issued'
        scope=[f"s{a['block']}",1]
        assert r['scope']==scope and r['stream']==0 and r['source_reads']==2*lock['bytes']
        assert r['evidence']==dict(cue=item['cue'],source=lock['source'],subtitle_stream=3,time_base='1/1000')
        ticks=[5250,5500] if i>=5 else [item['pts']]
        assert r['ticks']==ticks
        version=2 if i>=4 else 1
        generation=[version,int(i>=5)] if a['arm'].startswith('coarse') else None
        local=[[0,3],[3,'srt'],[version,3,'1/1000'],[0,'1/1000',ticks,'rgb24']]
        parents={}
        assert [op['node'] for op in r['ops']]==list('DSUK')
        for op,params,dep in zip(r['ops'],local,['','D','S','D']):
            node=op['node']
            key=digest([lock['source'],'mux1',*scope,node,params,[parents[dep]] if dep else [],
                        lock['tools']['ffmpeg']['sha'],lock['tools']['ffprobe']['sha'],generation])
            assert op['key']==key
            parents[node]=digest([key,op['sha']])
            if node=='K':
                assert op['sha']==item['rgb']
            hit=op['hit']
            counters['hits' if hit else 'misses']+=1
            if not hit:
                counters[node]+=1
                if node=='K':
                    counters['selected_frames']+=len(ticks)
            for k in ('written','read','evicted','sync_ns','wait_ns'):
                counters[k]+=op[k]
            assert op['resident']<=a['cap_B']
            # The pair races on a warm set. Verify the hit/oversize set,
            # not the order of simultaneous touches.
            if hit:
                size,checksum=resident.pop(key)
                assert checksum==op['sha'] and size==op['read'] and not op['written']
                resident[key]=size,checksum
            else:
                assert not op['read'] and key not in resident
                if op['written']:
                    size=op['written']
                    reclaimed=0
                    while sum(v[0] for v in resident.values())+size>a['cap_B']:
                        reclaimed+=resident.pop(next(iter(resident)))[0]
                    assert reclaimed==op['evicted']
                    resident[key]=size,op['sha']
                elif a['arm']!='off':
                    assert node=='K' and op['oversize'] and a['cap_B']==32768
            assert sum(v[0] for v in resident.values())==op['resident']
        assert parents==r['parents']
    if not product:
        assert counters['written']-counters['evicted']==a['disk_B']
        assert counters['hits']+counters['misses']==32
    return counters


def summary(path,extra):
    data=[json.loads(line) for line in path.read_text().splitlines()]
    assert len(data)==(15 if extra else 30)
    arms=sorted(set(r['arm'] for r in data))
    failures=[dict(block=a['block'],arm=a['arm'],line=a.get('line')) for a in data if a['status']!='ok']
    if failures:
        raise RuntimeError(str(failures))
    stats={}
    values={}
    png={}
    for arm in arms:
        runs=[a for a in data if a['arm']==arm]
        assert [r['block'] for r in runs]==list(range(5))
        counts=[validate(a) for a in runs]
        metrics={k:median(a[k] for a in runs) for k in ('cpu_us','rss_peak_B','disk_B','allocated_B','inblock','oublock')}
        for k in runs[0]['proc_io']:
            metrics[k]=median(a['proc_io'][k] for a in runs)
        for key in ('ffmpeg','ffprobe','python'):
            metrics['sampled_'+key]=[a['sampled_children'].get(key,0) for a in runs]
        for k in ['hits','misses','D','S','U','K','selected_frames','written','read','evicted','sync_ns','wait_ns']:
            if arm!='npm':
                metrics[k]=median(c[k] for c in counts)
        times={}
        for i in range(len(runs[0]['rows'])):
            times[events[i]]=[a['rows'][i]['complete_ns'] for a in runs]
            times[events[i]+'_first']=[a['rows'][i]['first_ns'] for a in runs]
        times['sequence']=[a['sequence_ns'] for a in runs]
        if arm!='npm':
            times['pair']=[a['pair']['complete_ns'] for a in runs]
        else:
            for a in runs:
                for r in a['rows']:
                    v=r['receipt']['png']
                    assert png.setdefault(r['label'],v)==v
        values[arm]=times
        metrics['median_ms']={k:round(median(v)/1e6,3) for k,v in times.items()}
        stats[arm]=metrics
    contrasts={}
    for arm in arms:
        if arm in ['npm','off']:
            continue
        for ref in ['off']+([arm.replace('fine','coarse')] if arm.startswith('fine') else []):
            contrasts[arm+' vs '+ref]={}
            for event,x in values[arm].items():
                if event.endswith('_first'):
                    continue
                delta=[b-a for a,b in zip(x,values[ref][event])]
                wins=sum(t>0 for t in delta)
                contrasts[arm+' vs '+ref][event]=dict(wins=wins,median_saved_ms=round(median(delta)/1e6,3),
                    passes=wins>=4 and median(delta)>0)
    return dict(n=5,failures=failures,delivered=len(data)*8-(0 if extra else 20),
                product_png=png,stats=stats,paired=contrasts)


paths=list(map(Path,sys.argv[1:])) or [base/'primary.jsonl',base/'pressure.jsonl']
assert len(paths)==2
print(json.dumps(dict(primary=summary(paths[0],False),supplement=summary(paths[1],True)),indent=2))
