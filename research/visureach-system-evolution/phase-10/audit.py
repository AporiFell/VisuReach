"""Read-only replay from committed projections, or regenerate projections from two fresh labs."""
from pathlib import Path
import json
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
NAMES=['bad','empty','retry','retry-auto','auto','absent','goal','no-goal','reopen','revision','denied','cancel','cancel-hit','tiny','over','long']


def project(dst,main,cases):
    dst.mkdir(exist_ok=False)
    for name,folder in [('main',main),('cases',cases)]:
        lines=(folder/'checked.jsonl').read_text()
        assert len(lines.splitlines())==32 and '/tmp/' not in lines
        (dst/(name+'.jsonl')).write_text(lines)
    (dst/'exports.json').write_text((cases/'exports.json').read_text())
    # Nothing from the host paths, task IDs, ledgers, PNGs or raw RPC envelopes.
    refs={}
    for folder in [main,cases]:
        for row in map(json.loads,(folder/'checked.jsonl').read_text().splitlines()):
            calls=json.loads((folder/(row['label']+'-'+row['arm'])/'raw.json').read_text())
            answers=[]
            for op,_,blocks in calls:
                if op!='video_text_search' or not blocks[0]['text'].startswith('{'):
                    continue
                val=json.loads(blocks[0]['text'])
                answers.append([val['source_sha256'],val['result_ref'],val.get('track_ref')])
            assert refs.setdefault(row['signature'],answers)==answers
    (dst/'citations.json').write_text(json.dumps(refs,separators=(',',':'),sort_keys=True)+'\n')


def audit(src):
    if not __debug__:
        raise RuntimeError('assertions must be enabled')
    refs=json.loads((src/'citations.json').read_text())
    exports=json.loads((src/'exports.json').read_text())
    records=[]
    pairs={}
    for study in ('main','cases'):
        rows=list(map(json.loads,(src/(study+'.jsonl')).read_text().splitlines()))
        assert len(rows)==32
        records+=rows
        for i in range(0,len(rows),2):
            a,b=sorted(rows[i:i+2],key=lambda x:x['arm'])
            name=a['label']
            assert name not in pairs and a['arm']=='A' and b['arm']=='B'
            pairs[name]=(a,b)
            for k in ('label','signature','ledger','track_refs','registry','failed','audioprobes','source','fixture'):
                assert a[k]==b[k],(k,name)
            assert b['extract']<=a['extract'] and b['held']<=1048576
            for r in (a,b):
                ids=refs[r['signature']]
                assert r['exit']==0 and len(ids)==len(r['ledger'])
                assert sum(bool(t) for _,_,t in ids)==r['track_refs']
                assert ids[0][0]==r['source']
                assert all(s==r['source'] for s,_,_ in ids) if name!='revision' else ids[1][0]!=r['source']
                assert all(i.startswith('vo-') and len(i)==67 for _,i,_ in ids)
                assert r['starts']==1+sum(r[k] for k in ('python','ffmpeg','ffprobe'))
                assert min(r['ms'],r['cpu'],r['rss'],r['aggregate'])>0
            if study=='main':
                n=int(name.split('-q')[1])
                assert a['refs']==b['refs']==n==a['extract']==a['subprobes']
                assert b['extract']==b['subprobes']==1 and b['hits']==n-1
                assert a['images']==b['images']==4 and a['decoders']==b['decoders']==8
                assert a['starts']-b['starts']==2*(n-1)
                assert [r['arm'] for r in rows[i:i+2]]==list('AB' if name[1] in '14' else 'BA')
                assert all(t[-1]==0 for t in b['ledger'])
    assert len({r['registry'] for r in records})==1
    totals={k:sum(r.get(k,0) for r in records) for k in ('images','track_refs','failed')}
    totals['text_results']=sum(len(r['ledger']) for r in records)
    print('trajectories',len(records),totals)
    gate=True
    for n in (1,2,8,16):
        group=[pairs[f'p{i}-q{n}'] for i in range(1,5)]
        joint=sum(b['ms']<a['ms'] and b['cpu']<a['cpu'] for a,b in group)
        def med(key):return [median(r[k][key] for r in group) for k in (0,1)]
        def values(key):return [100*(1-b[key]/a[key]) for a,b in group]
        print('n',n,'both faster',joint)
        for key in ('ms','cpu','aggregate','rss','text_ms','starts'):
            print(key,'A/B',*(round(x,3) for x in med(key)),
                  'paired reduction %',*(round(v,3) for v in values(key)),'median',round(median(values(key)),3))
        if n>=8:
            peak=med('aggregate')
            gate &= (joint>=3 and min(median(values(k)) for k in ('ms','cpu'))>=15 and peak[1]<=1.1*peak[0])
    assert exports['over']['bytes']>1048576
    for name,counts in zip(NAMES,[(3,1),(3,3),(3,2),(3,2),(4,1),(0,0),(4,2),(2,2),
                                 (4,2),(2,2),(2,1),(3,2),(4,2),(3,3),(2,2),(8,1)],strict=True):
        a,b=pairs[name]
        assert (a['extract'],b['extract'])==counts
        if name in ('empty','absent','no-goal','tiny','over'):
            assert b['held']==b['hits']==0
        if name in ('cancel','cancel-hit','revision'):
            assert a['failed']==b['failed']==1
        if name=='auto':
            assert b['audioprobes']==3 and b['ledger'][1][:4]==['completed','subtitle',None,0]
        if name=='goal':
            assert [v[-1] for v in b['ledger']]==[0,0,1,1]
        if name=='revision':
            assert b['ledger'][0][3]>0 and b['ledger'][1][3]==0
    print('projection checks passed; heavy research gate:',bool(gate),'(not product approval)')


if __name__=='__main__':
    if len(sys.argv)==4:
        dest,main,cases=map(Path,sys.argv[1:])
        project(dest,main,cases)
    else:
        dest=Path(sys.argv[1]) if len(sys.argv)==2 else HERE/'records'
    audit(dest)
