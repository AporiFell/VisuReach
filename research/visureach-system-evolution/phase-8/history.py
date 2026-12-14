"""Retrospective, read-only decomposition of the eight old direct pairs, no tool launches."""
from pathlib import Path
import json,sys,hashlib,itertools
from statistics import median, mean

def sha(data):
    return hashlib.sha256(data).hexdigest()

src=Path(sys.argv[1])
assert __debug__
assert sha((src/'judged.json').read_bytes())=='fd5aac5d6bbf1e26d4fa8a284d70d67a11becd5041219d70d44421edaf1dc67f'
summary=json.loads((src/'judged.json').read_bytes())
costs=dict(summary['costs'])
for a,r in summary['packages'].items():
    top=src/'measured'/a
    assert sha((top/r['filename']).read_bytes())==r['tgz_sha256']
    files=top/'instance/node_modules'/r['name']
    hashes={p.relative_to(files).as_posix():sha(p.read_bytes()) for p in files.rglob('*') if p.is_file()}
    assert len(hashes)==r['installed_files']
    assert sha(json.dumps(hashes,sort_keys=True).encode())==r['manifest_sha256']
    if a=='audit':
        baseline=hashes
    else:
        assert list(k for k,v in hashes.items() if baseline.get(k)!=v)==['video_observer_offline060/python/evidence.py']
expected='03e7eb39ded5da38b58d374ec33868969a9c22de5885f4cbb71534cea83908a2'
assert sha((src/'sealed3/media/H1.mkv').read_bytes())==expected
data={}
from collections import Counter
root=src/'measured'
raw=(root/'rows.jsonl').read_bytes()
assert sha(raw)=='1d2691d0762d14e4be3df68d6ed076d207a072657a0bdda0469ba6ec7c3be9fe'
rows=[json.loads(line) for line in raw.splitlines()]
archive=(src/'costed.json').read_bytes()
assert sha(archive)=='e4e4cf0b57b936cec98b74b22175ba6b851f9cf12da240a8ca29c2f38dd2e1f9'
report=json.loads(archive)
assert len(costs)==len(rows)==94 and list(costs)==[r['label'] for r in rows]
assert Counter(r['mode'] for r in rows)==summary['checks']
arms=('audit','candidate')
assert list(costs)[:48]==[f'P-{i}-{m}-{a}-{t}' for i in range(1,5)
    for m in ['direct','stop','full'] for a in (arms if i%2 else arms[::-1]) for t in ('empty','restart')]
last={}
for r in rows:
    c=r['cost']
    label=r['label']
    assert costs[label]==c
    d=root/r['folder']
    last[d]=c['cache_bytes']
    assert Counter(['node',*(d/(label+'.count')).read_text().splitlines()])==c['launches']
    for tool,key in [('delivery_request','image_ms'),('claim_verify','proof_ms')]:
        assert next((q['at'] for q in r.get('trace',[]) if q['name']==tool),None)==c[key]
    if label.startswith('P-'):
        hit=label.endswith('restart')
        assert r['new'][0]['reused_index']==hit
        assert bool(r['before']['journals'])==hit
    if r['mode']=='H2':
        times=[q['elapsed'] for q in r['trace'] if q['name']=='video_text_search']
        print(label,'search',times,round(sum(times),2))
for d,size in last.items():
    assert sum(p.stat().st_size for p in (d/'cache').rglob('*') if p.is_file())==size
print('final cache trees',len(last))
for arm in (*arms,None):
    subset=[c for k,c in costs.items() if arm is None or (k.startswith('P-') and arm in k)]
    print(arm,len(subset),*[round(sum(c[k] for c in subset),2) for k in ['total_ms','cpu_ms']],
          max(c['rss_kib'] for c in subset),sum(sum(c['launches'].values()) for c in subset))
for key,record in report.items():
    m,t=key.split('-')
    pairs=[[costs[f'P-{i}-{m}-{a}-{t}'] for a in arms] for i in range(1,5)]
    times=[[c['total_ms'] for c in group] for group in zip(*pairs)]
    assert times==record['total_ms_by_round']
    for name,group in zip(arms,zip(*pairs)):
        assert {k:median(sum(c[k].values()) if k=='launches' else c[k] for c in group)
                for k in group[0]}==record[name]
    a,b=map(median,times)
    wins=sum(u>v for u,v in zip(*times))
    assert (round(b-a,3),round(100*(a-b)/a,2),wins)==(record['delta_ms'],record['saving_pct'],record['wins'])
    left,right=map(record.get,arms)
    ok=(right['rss_kib']<=1.15*left['rss_kib'] and right['cache_bytes']<=1.05*left['cache_bytes']
        and all(sum(y['launches'].values())<=sum(x['launches'].values()) for x,y in pairs))
    ok &= b-a<=50 if m=='direct' else (b<=.95*a and wins>=3 and
        all(right[k]<=left[k] for k in ('image_ms','proof_ms','cpu_ms')))
    assert ok== (not record['failed'])
    print(key,a,b,round(b-a,3),wins,ok)
for line in (src/'measured/rows.jsonl').read_bytes().splitlines():
    if b'"mode": "direct"' not in line:continue
    r=json.loads(line)
    l=r['label']
    assert r['cost']==costs[l]
    _,i,mode,arm,cache=l.split('-')
    assert mode=='direct' and r['name']=='H1' and not r.get('failure') and r['clean']
    calls=r['trace']
    assert [q['name'] for q in calls]==['video_open','observation_goal','delivery_request','claim_verify']
    assert calls[2]['args']['pts']==[3050]
    p=json.loads(calls[3]['blocks'][0]['text'])
    assert p['video_sha256']==expected and p['source_integrity']=='verified'
    item,=p['items']
    assert item['frame']['pts']==3050 and item['frame']['source_frame']==1
    assert item['original_sha256']==item['redecoded_sha256']=='b587a1d57e4a60ee622211e42936a5f119b9efa43df08b98f118677384f27642'
    c=r['cost']
    assert c['launches']==({'python':1,'ffmpeg':3,'ffprobe':3,'node':1} if cache=='empty' else {'ffmpeg':1,'ffprobe':1,'node':1})
    rpc=[q['elapsed'] for q in calls]
    pre=calls[0]['at']-rpc[0]
    total=c['total_ms']
    data[int(i),cache,arm]=[pre,*rpc,total-sum(rpc)-pre,total,total-rpc[0],c['cpu_ms']]
assert len(data)==16
for tier in ['empty','restart']:
    print(tier,'before_open open goal deliver verify gaps total total_without_open cpu, ms')
    a,b=([data[i,tier,k] for i in range(1,5)] for k in ['audit','candidate'])
    diff=[[y-x for x,y in zip(v,w)] for v,w in zip(a,b)]
    for name,row in [('audit median',list(map(median,zip(*a)))),('candidate median',list(map(median,zip(*b)))),*[(f'C-A {i}',x) for i,x in enumerate(diff,1)],('mean paired',list(map(mean,zip(*diff)))),('median paired',list(map(median,zip(*diff))))]:
        print(name,*[round(x,3) for x in row])
    def md(x):return median(b[i][6] for i in x)-median(a[i][6] for i in x)
    print('drop each round', [round(md(j),2) for j in itertools.combinations(range(4),3)])
    obs=md(range(4))
    two=sum(abs(median(x[6] for x in f)-median(y[6] for y in g))>=abs(obs)-1e-9 for s in itertools.product((0,1),repeat=4) for f,g in [list(zip(*[(y,x) if swap else (x,y) for x,y,swap in zip(a,b,s)]))])
    print('paired swaps, absolute median gap at least observed (descriptive only)',two,'/ 16')
