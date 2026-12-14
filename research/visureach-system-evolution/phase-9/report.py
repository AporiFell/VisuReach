"""Sanitize local observations, check the paired design, and emit comparable totals."""
from collections import defaultdict
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from adapt import RC, EW, PL, HERE, ROOT, PLUGIN
from matrix import primary, decoding, boundary
from observe import cost, check, digest
from media import sha


def read(path):
    return json.loads(path.read_text())


def collect(root, folders):
    oracle=read(root/'oracle.json')
    data=[]
    order=[]
    for folder in folders:
        for line in (folder/'rows.jsonl').read_text().splitlines():
            r=json.loads(line)
            arm=r['arm']
            label=r['label']
            d=folder/(label+'-'+arm)
            src=oracle[r['fixture']]
            assert r['exit']==0 and sha((root/'media'/(r['fixture']+'.mkv')).read_bytes())==src['seal']['source']
            trace=read(d/'raw.json')
            if not r.get('expected'):
                sig,images,refs=check(trace,d,src)
                assert (r['signature'],r['images'],r['refs'])==(sig,images,refs)
            elif r['expected']=='missing duration':
                assert 'Missing last-frame duration' in trace[0][2][0]['text']
            else:
                assert 'Source bytes changed' in json.dumps(trace)
            # Compare user-visible responses in addition to the evidence receipts.
            # Dynamic task/evidence IDs are resolved separately, not universal hashes.
            if r.get('expected')=='missing duration':
                r['error_clock_body']='"body":' in trace[0][2][0]['text']
            else:
                r['headers']=digest([re.sub(r'\b(?:task|ev)-[a-z0-9-]+','ID',b[0]['text'])
                    for k,a,b in trace if k in ('video_open','observation_goal','delivery_request')])
                journal=[json.loads(l) for path in (d/'cache/active-journal-v3').glob('*.jsonl')
                         for l in path.read_text().splitlines() if l.strip()]
                calls=[e for e in journal if e.get('event')=='extension_call']
                for op,args,blocks in trace:
                    if op=='delivery_request':
                        receipt,=[e for e in journal if e['event']==op]
                        assert [f['pts'] for f in receipt['frames']]==args['pts']
                        r['native_png_B']=sum(next(f for f in (d/'cache').rglob(
                            'frame_%s.png'%row['source_frame']) if f.parent.name=='native').stat().st_size
                            for row in receipt['frames'])
                    if op=='claim_verify':
                        item,=[e for e in journal if e['event']=='claim_verification']
                        v=json.loads(blocks[0]['text'])
                        assert v['items']==item['items'] and calls[-1]['result_ref']==v['result_ref']
                if label=='sub-change':
                    good=[json.loads(b[0]['text']) for k,a,b in trace
                          if k=='video_text_search' and b[0]['text'].startswith('{')]
                    assert [a['source_sha256'] for a in good]==[oracle[n]['seal']['source'] for n in ('text','swap')]
                    assert digest(good)==r['signature'] and good[0]['items'] and not good[1]['items']
                    assert len(calls)==3 and calls[1]['status']=='failed'
                    assert [a['result_ref'] for a in good]==[calls[i]['result_ref'] for i in (0,2)]
                    r['failed_ms']=next(t for k,t,end in r['calls'] if k=='video_text_search' and
                                        end==r['calls'][3][2])
            counts=cost(d)
            assert counts['starts']==r['starts']
            r.update(counts)
            r['aggregate']=r['aggregate'] or None
            ev=r.pop('events',[])
            r['intermediate_B']=max([e.get('bytes',0) for e in ev]+[0])
            for key in ('producer_ms','validation_ms','parse_ms','filter_ms','keyword_page_ms'):
                if any(key in e for e in ev):
                    r[key]=round(sum(e.get(key,0) for e in ev),4)
            r['hits']=sum(e.get('hit',False) for e in ev)
            r['fallbacks']=[e['fallback'] for e in ev if 'fallback' in e]
            if label=='local':
                r['source_hashes']=sum('sourceRead' in e for e in ev)
                r['invalidations']=sum(bool(e.get('invalidate')) for e in ev)
            r['clock_state']=next((e['clock'] for e in ev if 'clock' in e),None)
            r['groups']=next((e['windows'] for e in ev if 'windows' in e),None)
            # Parser passes on our specific corpus. Every successful original export
            # enters the Python parser, noncanonical JS attempts delegate again.
            r['parses']=r['extract'] if arm=='original' else (
                sum(e.get('parsed',False) for e in ev)+2*r['fallbacks'].count('parse'))
            if label=='sub-change':  # both successful exports parsed, including delegated rebind
                r['parses']=r['extract']
            calls=r.pop('calls')
            r['tools']=len(calls)
            r['steps_ms']={op:round(sum(t for k,t,_ in calls if op==k),3) for op,_,_ in calls}
            q=[(t,end) for k,t,end in calls if k=='video_text_search']
            if label in ('sub-text','sub-large'):
                r['prefix_ms']={str(i):[q[i-1][1],round(sum(v[0] for v in q[:i]),3)] for i in (1,2,4,8,16)}
            ticks=[a['pts'] for k,a,b in trace if k=='delivery_request']
            if ticks:
                r['requested']=ticks[0]
            if q:
                answers=[json.loads(b[0]['text']) for k,a,b in trace
                         if k=='video_text_search' and b[0]['text'].startswith('{')]
                r['text_states']=[[a.get('channel'),a['status'],len(a.get('items',[])),
                                   a.get('next_cursor'),a.get('stream',{}).get('index')] for a in answers]
            r['tree']=digest({str(f.relative_to(folder/arm/PLUGIN)):sha(f.read_bytes())
                for f in (folder/arm/PLUGIN).rglob('*') if f.is_file() and '__pycache__' not in f.parts})
            order.append([label,arm])
            data.append(r)
    return dict(version=1,rc=RC,ew=EW,pl=PL,host=dict(python=platform.python_version(),
        kernel=platform.release(),node=subprocess.check_output(['node','-v'],text=True).strip(),
        ffmpeg=subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]),
        inputs={n:dict(**v['seal'],bytes=v['bytes'],missing=v['missing'],rgb_digest=digest(v['rgb']),
                       keyframes=len(v['keys'])) for n,v in oracle.items()},
        receipts=[sha((f/'rows.jsonl').read_bytes()) for f in folders],order=order,
        audio=read(folders[-1]/'audio.json') if (folders[-1]/'audio.json').exists() else None,runs=data)


def verify(result):
    assert __debug__ and result['rc']==RC and result['ew']==EW and result['pl']==PL
    groups=defaultdict(dict)
    for r in result['runs']:
        assert r['exit']==0 and r['ms']>0 and r['rss']>0 and r['cpu']>0
        assert r['starts']==1+sum(r.get(k,0) for k in ('python','ffmpeg','ffprobe'))
        assert r['arm'] not in groups[r['label']]
        groups[r['label']][r['arm']]=r
    design=[*primary(),*decoding(),('local',['original','entries'],{})]
    if result.get('recheck'):
        design=[row for row in design if row[0] in
                ('clock-noduration-classic','clock-vfr-classic','sub-change','local')]
        assert not any(r.get('error_clock_body') for r in result['runs'])
    if result.get('boundary'):
        design=list(boundary())
    assert result['order']==[[label,a] for label,arms,_ in design for a in arms]
    assert [(r['label'],r['arm']) for r in result['runs']]==[tuple(x) for x in result['order']]
    assert len(result['inputs'])==9
    if not result.get('boundary'):
        assert len(result['audio']['tests'])==3 and all(t['samples']==32000 for t in result['audio']['tests'])
    for label,arms,_ in design:
        g=groups[label]
        assert list(g)==arms
        for key in ('fixture','mode','registry','headers','signature','expected','requested','text_states','tools'):
            assert len({digest(r.get(key)) for r in g.values()})==1,(label,key)
        for a,r in g.items():
            if label.startswith('clock-'):
                delta=int(r['clock_state']=='propagated')
                assert g['original']['clock_probes']-r['clock_probes']==delta
                if a in ('truncate','stale','limit'):
                    assert r['clock_state']=='invalid'
                elif a=='clock' and r['mode']!='demand' and r['fixture']!='noduration':
                    assert delta==1
            if label in ('sub-text','sub-large'):
                assert (r['refs'],r['extract'],r['parses'])==(16,16 if a=='original' else 1,1 if a=='entries' else 16)
                assert r['text_states'][0]==r['text_states'][1]==r['text_states'][3]
            if label.startswith('decode-') or label.startswith('joint'):
                assert r['images']==len(r['requested']) and r['decoders']>=2
                assert 0<r['verify_decoders']<r['decoders'] and r['decoded']>=2*r['images']
            if label.startswith('joint'):
                assert r['tools']==12 and r['refs']==8 and r['images']==4
                assert (r['extract'],r['decoders'])==((8,8) if a=='original' else (1,2))
            if label=='local':
                assert r['reopen']==[False,True] and r['source_hashes']==7
                assert (r['invalidations'],r['extract'])==((0,4) if a=='original' else (1,3))
            if label=='sub-bad':
                assert r['extract']==(3 if a=='original' else 6)
            if label=='decode-drop':
                assert 'single-verify' in r['fallbacks']
            if label=='cancel':
                assert r['cancel_ms']>0
    for label in ([] if result.get('recheck') or result.get('boundary') else ['cancel','decode-drop']):
        assert groups[label]['group']['signature']==groups['decode-near']['original']['signature']
    print('verified',len(groups),'groups',len(result['runs']),'runs')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Enable assertions')
    args=sys.argv[1:]
    subset=args.pop(0)[2:] if args and args[0] in ('--boundary','--recheck') else None
    paths=list(map(Path,args))
    saved=ROOT/'docs/research/visureach-system-evolution/phase-9'
    if not paths:
        main=read(saved/'measurements.json')
        verify(main)
        patch=read(saved/'recheck.json')
        verify(patch)
        gaps=read(saved/'boundary.json')
        verify(gaps)
        assert patch['inputs']==main['inputs']==gaps['inputs']
        by_case={(r['label'],r['arm']):r for r in main['runs']}
        for r in patch['runs']:
            before=by_case[r['label'],r['arm']]
            for field in ('expected','signature','headers','registry','tools','starts',
                          'clock_probes','extract','hits','fallbacks'):
                assert r.get(field)==before.get(field), (r['label'],r['arm'],field)
    else:
        result=collect(paths[0],paths[2:])
        if subset:
            result[subset]=True
        verify(result)
        paths[1].write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
