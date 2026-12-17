"""Serial requests. Private raw receipts stay outside git."""
import argparse
import fcntl
import json
import os
import shutil
import subprocess as sp
import sys
import time
from hashlib import file_digest
from pathlib import Path

import psutil
from evaluate import IDS, native

HERE = Path(__file__).resolve().parent
SEAL = json.loads((HERE.parent/'uro-03/academic/videomme_media_hashes.json').read_bytes())['sha256']
NAMES = {'298':'4ZK-m01XSQ8', '381':'GWNzRtKzIRA', '644':'EVBCLAaflaw'}
CONFIG = {
    'baseline': ['joint','A','A','joint'],
    'diagnosis': ['profile A','profile reuse A'],
    'windows': ['one A','two A','two A','one A'],
    'ablate': ['A','reuse A','spatial A','views A','A'],
    'bundle': ['A','two reuse spatial views A','two reuse spatial views A','A'],
    'medium': ['one C','two reuse spatial C'],
}
CG = Path('/sys/fs/cgroup')


def verify(path, case):
    if not path.is_file():
        return 'missing'
    with path.open('rb') as f:
        if file_digest(f,'sha256').hexdigest() != SEAL[NAMES[case]]:
            return 'wrong_sha256'
    return 'matched'


def snapshot():
    def read(name):
        p = CG/name
        return p.read_text().strip() if p.exists() else None
    return dict(load=os.getloadavg(), cpu_max=read('cpu.max'), memory_max=read('memory.max'),
                memory_current=read('memory.current'), cpu_stat=read('cpu.stat'),
                memory_events=read('memory.events'), cpu_pressure=read('cpu.pressure'),
                steal=getattr(psutil.cpu_times(),'steal',None),
                free=shutil.disk_usage(os.environ['TMPDIR']).free,
                fs=sp.check_output(['stat','-f','-c','%T',os.environ['TMPDIR']],text=True).strip())


def signature(r):
    return {k:r[k] for k in IDS} | dict(native=native(r))


def extract(x):
    s=x['supervisor']
    out=dict(status=x['status'], cause=x['cause'], stage=x['stage'], wall=s['wall'],
             cpu=s['children_user']+s['children_sys'], monitor=s['self_user']+s['self_sys'],
             frames=x['frames'], input_sha=x['input_sha'], threads=x['peaks']['threads_max'],
             worker=x['worker_affinity'], sampler=x['sampler_affinity'], samples=x['number_samples'],
             disk=x['disk_peaks'], pages=x['pages'], stages=x['completed_stages'],
             **{k:x['peaks'].get(k,{}).get(k) for k in ('rss','pss')})
    if x['status']=='complete':
        r=x['request']
        out.update(binding=r['binding'], task=r['task'], d1=r['d1'], legs=r['legs'],
                   seals=signature(r), details=r['details'],
                   counts={k:v for k,v in r['measurement'].items() if not k.endswith('_ns')},
                   phases={k:v for k,v in r['lifecycle'].items() if k.endswith(('_wall','_cpu'))})
    return out


def require_short(root):
    path=root/'298-baseline/rows.jsonl'
    baseline=[json.loads(x) for x in path.read_bytes().splitlines()]
    if ([x['recipe'] for x in baseline]!=CONFIG['baseline'] or
        any(x.get('status')!='complete' or x.get('input_sha')!=SEAL[NAMES['298']]
            or x.get('matches') is not True for x in baseline)):
        raise ValueError('no verified short baseline')


def run(a):
    root=a.private.resolve()
    if root.is_relative_to(HERE.parents[2]):
        raise ValueError('private output must stay outside this repo')
    root.mkdir(exist_ok=True, mode=0o700)
    if not __debug__:
        raise ValueError('assertions required')
    if any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')):
        raise ValueError('use env.sh for common budget')
    lock=(Path(os.environ['TMPDIR'])/'u7.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
    if a.case=='control':
        src=root/'control.mkv'
        if not src.exists():
            from bursts import render
            render(src,180)
        fixture=json.loads((HERE.parent/'uro-04/relations/hash_check.json').read_bytes())
        with src.open('rb') as f:
            if file_digest(f,'sha256').hexdigest()!=fixture['source_sha']:
                raise ValueError('wrong control source')
        reference=None
    else:
        src=root/(NAMES[a.case]+'.mp4')
        status=verify(src,a.case)
        if status!='matched':
            print(json.dumps(dict(case=a.case,status='BLOCKED',reason=status)))
            return
        if a.case=='644' or (a.case=='381') != (a.plan=='medium'):
            raise ValueError('invalid stage')
        if a.case=='298' and a.plan!='baseline':
            require_short(root)
        if a.case=='381':
            require_short(root)
            stage=json.loads((root/'381-prefix.json').read_bytes())
            if (stage['source']!=SEAL[NAMES[a.case]] or stage['total']!=27881 or stage['roots']!=288
                    or [r['reuse'] for r in stage['runs']]!=[False,True,True,False]
                    or any(len(r['seals'])!=288 or r['seals']!=stage['runs'][0]['seals'] for r in stage['runs'])):
                raise ValueError('equal-work diagnostic required')
        reference=signature(json.loads((HERE.parent/'uro-06/results/298-U5-replay.json').read_bytes())['request']) if a.case=='298' else None
    if set(a.cores+[a.monitor])-os.sched_getaffinity(0) or len(set(a.cores+[a.monitor]))!=3:
        raise ValueError('need separate monitor and two available worker CPUs')
    dest=root/(a.case+'-'+a.plan)
    dest.mkdir()
    # One sampler, one worker tree. External contention cannot be excluded.
    for index, recipe in enumerate(CONFIG[a.plan]):
        *options, mode=recipe.split()
        path=dest/f'{index}.json'
        pre=snapshot()
        if a.case!='control':
            quota,period=pre['cpu_max'].split()
            if quota!='max' and int(quota)<2*int(period):
                raise ValueError('below two-CPU budget')
            minimum=(10 if a.case=='381' else 4)<<30
            if pre['free']<minimum or pre['fs'] in ('ramfs','tmpfs'):
                raise ValueError('insufficient private disk reserve')
            if pre['memory_max']!='max' and int(pre['memory_max'])-int(pre['memory_current'])<4<<30:
                raise ValueError('insufficient measured memory headroom')
        start=time.time_ns()
        p=sp.run(['taskset','-c',str(a.monitor),sys.executable,'-B',HERE/'worker.py',src,path,
                  '--cpu',','.join(map(str,a.cores)),'--mode',mode,'--seconds',
                  {'control':'120','298':'600','381':'510'}[a.case]],
                 env=dict(os.environ,U7=' '.join(options),URO6_D1='off' if mode=='joint' else 'joint'))
        row=dict(index=index,recipe=recipe,pre=pre,start=start,end=time.time_ns(),post=snapshot(),
                 case=a.case,plan=a.plan,exit=p.returncode)
        if path.exists():
            row.update(extract(json.loads(path.read_bytes())))
            if 'seals' in row:
                if reference is None:
                    reference=row['seals']
                row['matches']=row['seals']==reference
        with (dest/'rows.jsonl').open('a') as f:
            print(json.dumps(row,separators=(',',':')),file=f)
        if p.returncode or row.get('matches') is False or row.get('status')=='failed':
            raise RuntimeError('failed gate, see private diagnostics')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('private',type=Path)
    parser.add_argument('case',choices=['control',*NAMES])
    parser.add_argument('plan',choices=CONFIG)
    parser.add_argument('--cores',type=int,nargs=2,default=[1,2])
    parser.add_argument('--monitor',type=int,default=0)
    run(parser.parse_args())
