"""Real Q6 short-window compute + whole PTS enumeration, not benchmark QA.

Run with the pinned repository and a local, authorized Video-MME v1 copy.
Emits no question text, reference answers, candidate thumbnails or videos.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SELECTION = HERE/'videomme_sample.json'
PTS_GROUPS = [[0,5,10,15],[5,10,15,20]]
BASE = '960f806af62e8410dd8e60a48c29f384caa1001d'

def load_question(meta, qid):
    import pyarrow.parquet as pq
    from videomme_sample import META_SHA
    if hashlib.sha256(meta.read_bytes()).hexdigest()!=META_SHA:
        raise ValueError('wrong annotation bytes')
    rows = pq.ParquetFile(meta).read(columns=['question_id','question']).to_pylist()
    q, = [r['question'] for r in rows if r['question_id']==qid]
    return q

def child(repo, path, qid, question, reuse):
    import resource
    cpu_before = resource.getrusage(resource.RUSAGE_SELF)
    sys.path.insert(0,str(repo/'research'/'visureach-system-evolution'/'aks-l-qcsf6'))
    from checkpoint import Checkpoint, Limits, source_digest, trace
    source = source_digest(path)
    grant = dict(task_id='academic:'+qid, source=source, scope='whole:stream0:v1')
    steps = [dict(calls=[dict(algorithm='delta',query=json.dumps({'points': ids}),limit=4,
                            gap='Fixed resource comparison',expect='Sparse delta only')]) for ids in PTS_GROUPS]
    stop = {'stop':'UNKNOWN','reason':'Fixed trajectory complete; no answer or evidence asserted'}
    with Checkpoint(path, grant, allowed_root=path.parent, enable=['delta'], observer=False,
                    reuse=reuse, capacity=64<<20) as cp:
        req = cp.run(question,trace([*steps,stop]),limits=Limits(),mode='regression')
        rows = req['view']['history']
        if req['reason']!=stop['reason'] or len(rows)!=len(PTS_GROUPS) or any(h.get('error') for h in rows):
            raise RuntimeError('unsupported source or fixed request failed')
        keep = []
        for ids,h in zip(PTS_GROUPS,rows):
            v = dict(h['result'])
            v.pop('metrics',None)
            if v.get('support')!=ids or v.get('status')!='UNKNOWN' or not v.get('proposal_only'):
                raise RuntimeError('wrong sparse or evidence semantics')
            if len(v['candidates']) != len(ids)-1:
                raise RuntimeError('lost measurements')
            keep.append(v)
        data=json.dumps(keep,sort_keys=True,separators=(',',':'),allow_nan=False)
        metrics=cp.stats()['adapters']
    end = resource.getrusage(resource.RUSAGE_SELF)
    return dict(source_sha256=source, normalized_outputs_sha256=hashlib.sha256(data.encode()).hexdigest(),
                metrics=metrics, complete=True,
                observer_runs=0, claims_verified=0, qa_answers=0,
                worker_cpu_s=end.ru_utime+end.ru_stime-cpu_before.ru_utime-cpu_before.ru_stime)

def run(repo, path, qid, question, mode):
    import psutil
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start=time.perf_counter()
    deadline = start + 420
    timed_out=False
    with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as err:
        inp.write(json.dumps(question).encode()); inp.seek(0)
        p=subprocess.Popen([sys.executable,'-B',__file__,'--child',str(repo),str(path),qid,mode],
                           stdin=inp,stdout=output,stderr=err,start_new_session=True)
        root=psutil.Process(p.pid); peak=0
        while p.poll() is None:
            if time.perf_counter() > deadline:
                import signal
                try: os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                timed_out=True
                break
            rss=0
            try:
                for x in [root,*root.children(recursive=True)]:
                    try: rss+=x.memory_info().rss
                    except psutil.NoSuchProcess: pass
            except psutil.NoSuchProcess:
                pass
            peak=max(peak,rss)
            time.sleep(.015)
        p.wait(); output.seek(0); out=output.read()
        error_bytes=err.tell()
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cost=dict(wall_s=round(time.perf_counter()-start,6),
              cpu_s=round(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,6),
              sampled_process_tree_rss_mib=round(peak/2**20,3))
    if p.returncode:
        return dict(mode=mode,complete=False,reason='time_limit' if timed_out else 'worker_failed/source_unsupported', diagnostics_bytes=error_bytes, **cost)
    return dict(mode=mode,**json.loads(out),**cost)

def main():
    p=argparse.ArgumentParser();p.add_argument('--child',nargs=4)
    p.add_argument('--repo',type=Path);p.add_argument('--media',type=Path)
    p.add_argument('--annotations',type=Path);p.add_argument('--out',type=Path)
    p.add_argument('--select-id',action='append',default=[])
    a=p.parse_args()
    if a.child:
        repo,path,qid,mode=a.child
        print(json.dumps(child(Path(repo),Path(path),qid,json.load(sys.stdin),mode=='reuse')))
        return
    if subprocess.check_output(['git','-C',a.repo,'rev-parse','HEAD'],text=True).strip()!=BASE:
        raise ValueError('pass pristine QCSF-6 checkout, not research branch')
    if subprocess.check_output(['git','-C',a.repo,'status','--porcelain','--untracked-files=all'],text=True).strip():
        raise ValueError('dirty QCSF-6 checkout')
    meta=json.loads(SELECTION.read_text())
    checksums=json.loads((HERE/'videomme_media_hashes.json').read_text())['sha256']
    selected=[x for x in meta['selection'] if not a.select_id or x['media_id'] in a.select_id]
    out=dict(baseline=BASE,selection_size=len(meta['selection']),offered=len(selected),
             qa_status='BLOCKED: local QA inference not configured', answers=0, full_dataset=False,
             question_policy='first official question by ID sets intent only, fixed support not a QA or evidence task',
             ffmpeg=subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0],
             python=platform.python_version(), peak_sample_interval_ms=15,
             scope='actual Q6 delta requests, stock task-private reuse vs stock disabled; not URO-03 speedup',
             fixed_support=PTS_GROUPS, results=[])
    for i,x in enumerate(meta['selection']):
        if x not in selected:
            continue
        path=a.media/f'{x["media_id"]}.mp4'
        qid=x['questions'][0]
        row=dict(video_id=x['video_id'],media_id=x['media_id'],duration=x['duration'],question_id=qid)
        if path.is_file() and path.stat().st_size==x['bytes']:
            with path.open('rb') as f:
                received=hashlib.file_digest(f,'sha256').hexdigest()
            approved=checksums.get(x['media_id'])
            if approved and approved!=received:
                raise ValueError('source differs from recorded official media member')
            if not approved:
                import zlib
                crc=0
                with path.open('rb') as f:
                    while chunk:=f.read(4<<20): crc=zlib.crc32(chunk,crc)
                if f'{crc:08x}'!=x['crc32']:
                    raise ValueError('source does not match official archive CRC')
            q=load_question(a.annotations,qid)
            modes=['cold','reuse'] if i%2==0 else ['reuse','cold']
            stats=[run(a.repo,path,qid,q,m) for m in modes]
            if all(r['complete'] for r in stats):
                if any(r['source_sha256'] != received for r in stats):
                    raise ValueError('source changed across a paired run')
                row['equivalent']=(stats[0]['normalized_outputs_sha256']==stats[1]['normalized_outputs_sha256']
                                   and stats[0]['source_sha256']==stats[1]['source_sha256'])
            row['rows']=stats
        else:
            row['blocked']='frozen media unavailable locally'
        out['results'].append(row)
        a.out.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
        print(row['video_id'],row.get('equivalent'),[r['wall_s'] for r in row.get('rows',[])],flush=True)

if __name__=='__main__':
    main()
