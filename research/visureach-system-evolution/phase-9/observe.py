"""Time the real static stdio interface, retain private traces, publish only summaries."""
import base64
from collections import Counter
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import threading
from time import perf_counter
from PIL import Image
from adapt import build, EW, PL, HERE, PLUGIN
from media import sha

sys.path.insert(0,str(HERE.parent/'phase-6'))
from replay import Client, close, env


def wrappers(folder, diagnostics):
    launch=folder/'bin'
    launch.mkdir()
    for name in ('ffprobe','ffmpeg','python'):
        exe=sys.executable if name=='python' else shutil.which(name)
        p=launch/name
        p.write_text('#!/bin/sh\nset -e\n'+
            'printf "%s\\n" "'+name+' $*" >> "$CDE_COUNTS"\n'+
            ('export FFREPORT="file=$CDE_LOG/ff-$$.log:level=40"\n' if diagnostics and name=='ffmpeg' else '')+
            'exec '+shlex.quote(exe)+' "$@"\n')
        p.chmod(0o700)
    return launch


def monitor(pid, end, peak):
    # Some kernels do not expose task/*/children. Collect only PPID and RSS.
    page=os.sysconf('SC_PAGE_SIZE')//1024
    while not end.wait(.03):
        tree={}
        rss={}
        for base in Path('/proc').iterdir():
            if not base.name.isdecimal():
                continue
            try:
                fields=(base/'stat').read_text().rsplit(')',1)[1].split()
                child=int(base.name)
                tree.setdefault(int(fields[1]),[]).append(child)
                rss[child]=int(fields[21])*page
            except (OSError,IndexError,ValueError):
                continue
        pending=[pid]
        total=0
        seen=set()
        while pending:
            item=pending.pop()
            if item not in seen:
                seen.add(item)
                total+=rss.get(item,0)
                pending.extend(tree.get(item,[]))
        peak[0]=max(peak[0],total)


def cost(folder):
    lines=(folder/'counts').read_text().splitlines()
    count=Counter([l.split()[0] for l in lines])
    clocks=sum(l.startswith('ffprobe ') and ('-show_frames' in l or 'frame=pts' in l) for l in lines)
    sub=sum(l.startswith('ffmpeg ') and '0:s:0' in l for l in lines)
    dec=[l for l in lines if l.startswith('ffmpeg ') and '-noautorotate' in l and '-frames:v' in l]
    out=dict(starts=1+len(lines),clock_probes=clocks,extract=sub,
             seeks=sum(' -ss ' in l for l in dec),decoders=len(dec),**count)
    reports=[]
    for p in folder.glob('ff-*.log'):
        text=p.read_text(errors='replace')
        if '-noautorotate' not in text or '-frames:v' not in text:
            continue
        m=re.search(r'video\): (\d+) packets read \((\d+) bytes\); (\d+) frames decoded',text)
        if m:
            reports.append([*map(int,m.groups()),'verify_observation_' in text])
    if reports and len(reports)==len(dec):
        out.update(packet_bytes=sum(r[1] for r in reports),decoded=sum(r[2] for r in reports),
                   verify_decoded=sum(r[2] for r in reports if r[3]),
                   verify_decoders=sum(r[3] for r in reports))
    return out


def digest(obj):
    return sha(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode())


def check(trace,folder,info):
    source=info['seal']['source']
    ids={}
    signature=[]
    references=[]
    journal,=(folder/'cache/active-journal-v3').glob('*.jsonl')
    events=[json.loads(l) for l in journal.read_text().splitlines() if l.strip()]
    deliveries=iter(e for e in events if e['event']=='delivery_request')
    calls=[e for e in events if e['event']=='extension_call' and e['tool']=='video_text_search']
    for op,args,blocks in trace:
        if op=='delivery_request':
            rec=next(deliveries)
            assert rec['video_sha256']==source
            assert sorted(f['pts'] for f in rec['frames'])==sorted(args['pts'])
            header,*pictures=blocks
            for f,pic in zip(rec['frames'],pictures,strict=True):
                i=info['pts'].index(f['pts'])
                assert f['source_frame']==i and f['time_base']==info['seal']['base']
                assert f['evidence_id'] in header['text']
                img=base64.b64decode(pic['data'],validate=True)
                assert sha(img)==f['attachment_sha256']
                native,=(
                    p for p in (folder/'cache').rglob(f'frame_{i}.png') if p.parent.name=='native')
                assert sha(native.read_bytes())==f['png_sha256']
                for data in [img,native.read_bytes()]:
                    assert sha(Image.open(io.BytesIO(data)).convert('RGB').tobytes())==info['rgb'][i]
                ids[f['evidence_id']]=f
                signature.append({k:v for k,v in f.items() if k!='evidence_id'})
        elif op=='claim_verify':
            v=json.loads(blocks[0]['text'])
            assert v['video_sha256']==source and v['source_integrity']=='verified'
            assert v['semantic_support']=='requires_independent_review'
            assert [i['evidence_id'] for i in v['items']]==args['evidence_ids']
            for item in v['items']:
                f=ids[item['evidence_id']]
                assert item['integrity']=='verified' and f['png_sha256']==item['original_sha256']==item['redecoded_sha256']
                assert all(item['frame'][k]==f[k] for k in ('pts','time_base','source_frame'))
                signature.append({k:v for k,v in item.items() if k!='evidence_id'})
        elif op=='video_text_search':
            v=json.loads(blocks[0]['text'])
            assert v['source_sha256']==source and v['metadata_only']
            receipt=calls[len(references)]
            assert v['result_ref']==receipt['result_ref']
            if v['status'] in ('completed','unavailable'):
                assert v.get('track_ref')
            references.append(v['result_ref'])
            signature.append([args,v])
    assert len(references)==len(calls)
    return digest(signature),len(ids),len(references)


def queries(n):
    spec=[(0,3,'moon',0),(0,3,'moon',0),(0,3,'moon',2),(0,3,'moon',0),
          (0,3,'pause',0),(0,3,'soleil',0),(0,1,'',0),(1,2,'',0),
          (.75,2.75,'',0),(4.5,5,'',0),(0,3,'moon',2),(0,3,'moon',4),
          (0,3,'moon',0),(.24,.25,'',0),(0,3,'',0),(0,3,'moon',0)]
    return [dict(start=a,end=b,query=q,cursor=c,page_size=2,channel='subtitle') for a,b,q,c in spec[:n]]


class Lab:
    def __init__(self,root,out,ew,pl):
        if not __debug__:
            raise RuntimeError('Enable assertions')
        self.root=root
        self.out=out
        out.mkdir(mode=0o700)
        self.oracle=json.loads((root/'oracle.json').read_text())
        self.plugins={}
        self.deps=dict(evidenweftPath=str(ew),prediloomPath=str(pl))
        for path,commit in [(ew,EW),(pl,PL)]:
            def git(*args):
                return subprocess.check_output(['git','-C',path,*args],text=True).strip()
            assert git('rev-parse','HEAD')==commit and not git('status','--porcelain')

    def run(self,label,arm,name,mode='demand',indices=(),requests=(),change=False):
        info=self.oracle[name]
        folder=self.out/(label+'-'+arm)
        folder.mkdir()
        src=self.root/'media'/(name+'.mkv')
        assert sha(src.read_bytes())==info['seal']['source']
        if arm not in self.plugins:
            self.plugins[arm]=build(self.out,arm)
        plugin=self.plugins[arm]
        if label=='local':
            from local import instrument
            instrument(plugin)
        diagnose=label.startswith(('decode','joint'))
        binpath=wrappers(folder,diagnose)
        scratch=folder/'scratch'
        scratch.mkdir()
        opts=dict(self.deps,ic01=mode!='classic', cacheDir=str(folder/'cache'),compactEvidence=False,
                  pythonPath=str(binpath/'python'),ffmpegPath=str(binpath/'ffmpeg'))
        cfg=folder/'cfg.json'
        cfg.write_text(json.dumps(opts))
        events=folder/'events'
        e=dict(env(),TMPDIR=str(scratch),PATH=str(binpath)+':'+os.environ['PATH'],
               CDE_EVENTS=str(events),CDE_LOG=str(folder),CDE_COUNTS=str(folder/'counts'),
               CDE_ARM=arm,CDE_LOCAL=str(src),CDE_SOURCE=info['seal']['source'],CDE_SEAL=json.dumps(info['seal']),
               CDE_EXTRACTOR=sha((plugin/'python/evidence.py').read_bytes()))
        trace=[]
        times=[]
        peak=[0]
        stopped=threading.Event()
        row=dict(label=label,arm=arm,fixture=name,mode=mode)
        if change:
            (folder/'input').mkdir()
            src=folder/'input/test.mkv'
            shutil.copy(self.root/'media'/'text.mkv',src)
        if label=='decode-drop':
            e['CDE_DROP']='proof'
        if label=='cancel':
            e['CDE_CANCEL']='delivery_request'
        start=perf_counter()
        with (folder/'stderr').open('wb') as err, subprocess.Popen(
            ['node',plugin/'mcp_stdio.js',cfg,src.parent],cwd=folder,env=e,
            stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=err) as proc:
            watcher=threading.Thread(target=monitor,args=(proc.pid,stopped,peak))
            watcher.start()
            try:
                c=Client(proc)
                def call(op,**args):
                    t=perf_counter()
                    result=c.rpc('tools/call',name=op,arguments=args)
                    end=perf_counter()
                    blocks=result['content']
                    trace.append((op,args,blocks))
                    times.append([op,round(1000*(end-t),3),round(1000*(end-start),3)])
                    if result.get('isError'):
                        raise ValueError(blocks[0]['text'])
                    return blocks
                c.rpc('initialize',protocolVersion='2025-11-25',capabilities={},clientInfo=dict(name='cde',version='1'))
                row['registry']=digest(c.rpc('tools/list')['tools'])
                try:
                    call('video_open',path=str(src),**({'analysis':'full'} if mode=='full' else {}))
                except ValueError as error:
                    if name!='noduration' or 'Missing last-frame duration' not in str(error):
                        raise
                    row['expected']='missing duration'
                if not row.get('expected'):
                    call('observation_goal',goal='Read the selected source frames and preserve unobserved gaps.')
                    for q in requests:
                        call('video_text_search',**q)
                    if label=='local':
                        call('observation_goal',goal='Recheck the same track for a different authorized goal.')
                        call('video_text_search',**requests[0])
                        call('video_open',path=str(src))
                        call('video_text_search',**requests[0])
                    if change:
                        shutil.copy(self.root/'media/swap.mkv',src)
                        try:
                            call('video_text_search',**requests[0])
                        except ValueError as error:
                            assert 'Source bytes changed' in str(error)
                        else:
                            raise AssertionError('changed source accepted')
                        call('video_open',path=str(src))
                        call('video_text_search',**requests[0])
                    if indices:
                        if label=='cancel':
                            try:
                                call('delivery_request',pts=[info['pts'][i] for i in indices],
                                     reason='Cancel test during decoding')
                            except ValueError as exc:
                                assert 'cancel' in str(exc).lower(), str(exc)
                                row['cancel_ms']=times[-1][1]
                                trace[-1]=('cancelled',trace[-1][1],trace[-1][2])
                                journals=(folder/'cache/active-journal-v3').glob('*.jsonl')
                                assert not any('delivery_request' in j.read_text() for j in journals)
                                assert not list((folder/'cache').rglob('batch-*'))
                            else:
                                raise AssertionError('cancellation missed')
                        blocks=call('delivery_request',pts=[info['pts'][i] for i in indices],
                                    reason='Inspect exact native frame states')
                        ids=re.findall(r'evidence_id=(\S+)',blocks[0]['text'])
                        assert len(ids)==len(indices),blocks[0]['text'][:180]
                        call('claim_verify',evidence_ids=ids)
                wall=1000*(perf_counter()-start)
            finally:
                usage=close(proc)
                stopped.set()
                watcher.join()
                (folder/'raw.json').write_text(json.dumps(trace))
        row.update(ms=round(wall,3),cpu=round((usage.ru_utime+usage.ru_stime)*1000,3),
                   rss=usage.ru_maxrss,aggregate=peak[0],calls=times,exit=proc.returncode,**cost(folder))
        if events.exists():
            row['events']=[json.loads(l) for l in events.read_text().splitlines()]
        if label=='local':
            j,=(folder/'cache/active-journal-v3').glob('*.jsonl')
            records=[json.loads(l) for l in j.read_text().splitlines() if l.strip()]
            row['reopen']=[r['reused_index'] for r in records if r['event']=='video_open']
            assert row['reopen']==[False,True] and not list(folder.rglob('*.mkv'))
        if change:
            vals=[json.loads(b[0]['text']) for op,a,b in trace if op=='video_text_search' and b[0]['text'].startswith('{')]
            assert len(vals)==2 and [v['source_sha256'] for v in vals]==[self.oracle[k]['seal']['source'] for k in ('text','swap')]
            assert vals[0]['items'] and not vals[1]['items']
            row.update(signature=digest(vals),expected='stale rejected then rebound')
        elif not row.get('expected'):
            sig,images,refs=check(trace,folder,info)
            row.update(signature=sig,images=images,refs=refs)
        row['cache']=sum(p.stat().st_size for p in (folder/'cache').rglob('*') if p.is_file())
        print(label,arm,row['ms'],row['starts'],row.get('clock_probes'),row.get('extract'),
              row.get('signature','-')[:9],flush=True)
        with (self.out/'rows.jsonl').open('a') as f:
            print(json.dumps(row),file=f)
        return row
