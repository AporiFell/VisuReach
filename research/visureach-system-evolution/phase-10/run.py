"""Paired real stdio replays; run from pinned checkout (see README)."""
from pathlib import Path
import argparse
import inspect
import json
import os
import sys
import textwrap
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'phase-9'))
import media
import observe as ob
from p10_proto import build, CAP

PIN = '07f91df2fd218c76179449426a7eecf23d1c08e7'
ORDERS = [(1,2,8,16), (16,8,2,1), (2,1,16,8), (8,16,1,2)]
FRAMES = [1, 3, 5, 7]


def scan(folder, stop, maxima):
    while not stop.wait(.025):
        size = 0
        try:
            for base, _, names in os.walk(folder/'scratch'):
                for name in names:
                    path = Path(base)/name
                    try:
                        n = path.stat().st_size
                        size += n
                        if name == 'text.srt':
                            maxima['srt_sample'] = max(maxima['srt_sample'], n)
                    except OSError:
                        pass
        except OSError:
            pass
        maxima['scratch_sample'] = max(maxima['scratch_sample'], size)


def verify(folder, label):
    rows = json.loads((folder/'raw.json').read_text())
    journals = list((folder/'cache/active-journal-v3').glob('*.jsonl'))
    records = [json.loads(s) for j in journals for s in j.read_text().splitlines() if s.strip()]
    receipts = [r for r in records if r['event']=='extension_call' and r['tool']=='video_text_search']
    answers = [json.loads(b[0]['text']) for op,a,b in rows if op=='video_text_search' and b[0]['text'].startswith('{')]
    ok = [r for r in receipts if r.get('result_ref')]
    assert len(ok)==len(answers)
    tasks = [r['task_id'] for r in records if r['event']=='goal']
    ledger = []
    for val,r in zip(answers,ok,strict=True):
        source = val['source_sha256']
        assert source == r['video_sha256'] and r['status']==val['status']
        assert val['metadata_only'] and val['result_ref']==r['result_ref']
        if label != 'no-goal' and not (label == 'revision' and len(ledger)):
            assert r['task_id'] and r['task_id'] in tasks
        elif label == 'no-goal':
            assert r.get('task_id') is None
        for field in ('result_ref','track_ref'):
            if field not in val:
                assert field=='track_ref' and val['status'] not in ('completed','unavailable')
                continue
            ident = val[field]
            file, = (folder/'cache/evidence-results-v3').glob('*/'+source+'/'+ident+'.json')
            raw = file.read_bytes()
            assert 'vo-'+media.sha(raw)==ident
            rec = json.loads(raw)
            assert rec['source_sha256']==source
            if field=='result_ref':
                assert rec['channel']==r['result_channel']
                assert rec['data']=={k:v for k,v in val.items() if k not in ('result_ref','track_ref')}
            else:
                assert rec['channel']=='track_metadata'
                assert rec['data']['present']==(val['status']=='completed')
                assert rec['data'].get('stream')==val.get('stream')
                assert rec['data']['channel']==val['channel']
        ledger.append([val['status'],val.get('channel'),val.get('subtitle_status'),len(val.get('items',[])),
                       val.get('next_cursor'),tasks.index(r['task_id']) if r.get('task_id') in tasks else None])
    if label=='goal':
        assert len(set(tasks))==2 and [r[-1] for r in ledger]==[0,0,1,1]
    if label in ('revision','cancel','cancel-hit'):
        failed, = [r for r in receipts if not r.get('result_ref')]
        assert failed['status']=='failed' and ('Source bytes changed' if label=='revision' else 'cancel') in failed['error']
    else:
        assert len(ok)==len(receipts)
    assert not list((folder/'scratch').glob('*.sheet'))
    counts = (folder/'counts').read_text().splitlines()
    return dict(ledger=ledger,track_refs=sum('track_ref' in v for v in answers),
                subprobes=sum('-select_streams s:0' in l for l in counts),
                audioprobes=sum('-select_streams a:0' in l for l in counts),
                failed=len(receipts)-len(ok))


def one(lab,label,arm,fixture,req,indices=(),change=False):
    folder=lab.out/(label+'-'+arm)
    stop=threading.Event()
    stats={'scratch_sample':0, 'srt_sample':0}
    t=threading.Thread(target=scan,args=(folder,stop,stats))
    t.start()
    try:
        row=lab.run(label,arm,fixture,indices=indices,requests=req,change=change)
    finally:
        stop.set()
        t.join()
    extra=verify(folder,label)
    events=row.pop('events',[])
    row.update(**stats, **extra, source=lab.oracle[fixture]['seal']['source'],
               text_ms=round(sum(t for name,t,_ in row['calls'] if name=='video_text_search'),3),
               held=max([e['packet'] for e in events] or [0]),
               hits=sum(e['replay'] for e in events))
    assert row['held'] <= CAP and row['exit']==0
    with (lab.out/'checked.jsonl').open('a') as f:
        print(json.dumps(row,separators=(',',':')),file=f)
    return row


def pair(lab,label,order,fixture,req,indices=(),change=False):
    result={arm:one(lab,label,arm,fixture,req,indices,change) for arm in order}
    a,b=result['A'],result['B']
    for key in ('signature','registry','ledger','track_refs','failed','audioprobes'):
        assert a[key]==b[key], (label,key)
    assert b['extract']<=a['extract']
    return a,b


def main_study(lab):
    for i,ns in enumerate(ORDERS):
        for n in ns:
            a,b=pair(lab,f'p{i+1}-q{n}','AB' if i in (0,3) else 'BA','text',ob.queries(n),FRAMES)
            assert a['extract']==a['subprobes']==n and b['extract']==b['subprobes']==1
            assert a['images']==b['images']==4 and a['refs']==b['refs']==n and b['hits']==n-1
            if n>=8:
                assert a['ledger'][5][3]==0   # Soleil is not on s:0


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('study',choices=['main','cases'])
    for key in ('fixtures','out','ew','pl'):
        p.add_argument(key,type=lambda x: Path(x).resolve())
    args=p.parse_args()
    if not args.fixtures.exists():
        media.create(args.fixtures)
    ob.build=build
    lab=ob.Lab(args.fixtures,args.out,args.ew,args.pl)
    if args.study=='main':
        main_study(lab)
    else:
        from cases import diagnostics
        diagnostics(lab,one,pair)
