"""Strict serial gate for full requests. Never accepts BLOCKED as a measurement."""
import argparse
import fcntl
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zlib

from trials import NAMES, SEAL, snapshot, extract, signature, require_short
from review import redact

HERE = Path(__file__).resolve().parent
U7 = HERE.parent/'uro-07'
FROZEN = json.loads((HERE.parent/'uro-03/academic/videomme_sample.json').read_bytes())
CONTROL = json.loads((HERE.parent/'uro-04/relations/hash_check.json').read_bytes())
PLANS = {
    'diagnosis': ['profile A','profile reuse spatial A'],
    'baseline': ['joint','A','A','joint'],
    'windows': ['one compact A','two compact A','two compact A','one compact A'],
    'packet': ['two A','two compact A','two compact A','two A'],
    'bundle': ['A','two compact spatial reuse A','two compact spatial reuse A','A'],
    'medium': ['one C','two compact spatial reuse C'],
    'extended': ['two compact spatial reuse C'],
}


def media(root, case):
    if case=='control':
        name, expected = 'control.mkv', CONTROL['source_sha']
        row = None
    else:
        key=NAMES[case]
        name,expected=key+'.mp4',SEAL[key]
        row,=[r for r in FROZEN['selection'] if r['video_id']==case]
        if (FROZEN['revision']!='ead1408f75b618502df9a1d8e0950166bf0a2a0b'
                or row['media_id']!=key):
            raise ValueError('archive identity')
    path=root/name
    if not path.is_file():
        raise FileNotFoundError('missing')
    with path.open('rb') as f:
        digest=file_digest(f,'sha256').hexdigest()
    if digest!=expected:
        raise ValueError('SHA-256 mismatch')
    if row:
        crc=0
        with path.open('rb') as f:
            for b in iter(lambda:f.read(1<<20), b''):
                crc=zlib.crc32(b,crc)
        if path.stat().st_size!=row['bytes'] or f'{crc:08x}'!=row['crc32']:
            raise ValueError('archive member length or CRC mismatch')
    return path,digest


def preflight(case,plan,root):
    path,digest=media(root,case)
    if case=='644' or (case!='control' and (case=='381')!=(plan in ('medium','extended'))):
        raise ValueError('wrong plan')
    if case=='control' and plan=='extended':
        raise ValueError('no extended control')
    if case!='control' and plan!='baseline':
        require_short(root)
    if case=='381':
        prefix=json.loads((root/'381-prefix.json').read_bytes())
        runs=prefix['runs']
        if (prefix['source']!=digest or prefix['roots']!=288 or prefix['total']!=27881 or
                [r['reuse'] for r in runs]!=[False,True,True,False] or
                any(len(r['seals'])!=288 or r['seals']!=runs[0]['seals'] for r in runs)):
            raise ValueError('prefix not verified')
        if plan=='extended':
            old=[json.loads(r) for r in (root/'381-medium/rows.jsonl').read_bytes().splitlines()]
            if (len(old)!=2 or any(r['deadline']!=510 or r['cause']!='wall' for r in old)
                    or old[-1]['stage']!='relations' or old[-1]['rss']>2400<<20
                    or (old[-1]['pages'] or {}).get('pairs_done',0)<5000):
                raise ValueError('insufficient headroom or progress for extended arm')
    return path,digest


def observations(raw):
    data=dict(io_pressure=[raw['system_io_pressure_'+s] for s in ('start','end')],
              host_iowait=raw['system_iowait_delta'])
    if raw['status']=='complete':
        r=raw['request']
        data.update(proof_pts=r['verification']['pts'],
                    proof_decodes=[leg['decoded'] for leg in r['mcp']['decoded']])
    return data


def run(root,case,plan):
    if not __debug__ or root.is_relative_to(HERE.parents[2]):
        raise ValueError('assertions and private scratch required')
    src,digest=preflight(case,plan,root)
    if any(os.environ.get(k)!='1' for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS')):
        raise ValueError('thread budget')
    if not {0,1,2}<=os.sched_getaffinity(0):
        raise ValueError('unavailable CPU set')
    lock=(Path(os.environ['TMPDIR'])/'u7.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    dest=root/f'{case}-{plan}'
    dest.mkdir(mode=0o700)
    ref=None
    if case=='control':
        ref=json.loads((U7/'results/reference.json').read_bytes())['native']
    if case=='298':
        ref=redact(signature(json.loads((HERE.parent/'uro-06/results/298-U5-replay.json').read_bytes())['request']))
    deadline=1800 if plan=='extended' else dict(control=120,**{'298':600,'381':510})[case]
    for index,recipe in enumerate(PLANS[plan]):
        *opts,mode=recipe.split()
        packet='compact' in opts
        opts=[k for k in opts if k!='compact']
        pre=snapshot()
        q,p=pre['cpu_max'].split()
        min_disk={'control':1,'298':4,'381':12}[case]<<30
        if (q!='max' and int(q)<2*int(p) or pre['free']<min_disk or
            pre['fs'] in ('ramfs','tmpfs') or pre['memory_max']!='max' and
            int(pre['memory_max'])-int(pre['memory_current'])<4<<30):
            raise ValueError('budget')
        log=dest/f'{index}.json'
        start=time.time_ns()
        proc=subprocess.run(['taskset','-c','0',sys.executable,'-B',HERE/'run8.py',src,log,
                             '--cpu','1,2','--mode',mode,'--seconds',str(deadline)],
                             env=dict(os.environ,U7=' '.join(opts),PACKET8=str(int(packet)),
                                      URO6_D1='off' if mode=='joint' else 'joint'))
        row=dict(start=start,end=time.time_ns(),case=case,plan=plan,recipe=recipe,index=index,
                 pre=pre,post=snapshot(),deadline=deadline,exit=proc.returncode,status='failed')
        if log.exists():
            raw=json.loads(log.read_bytes())
            row.update(extract(raw),**observations(raw))
            if 'seals' in row:
                r=raw['request']
                row.update(seals=redact(row['seals']),clock_sha=r['clock']['raw_sha'],pages=r['pages'])
                if case=='298':
                    base=json.loads((HERE.parent/'uro-06/results/298-U5-replay.json').read_bytes())['request']
                    if (r['clock']['raw_sha']!=base['clock']['raw_sha'] or
                            row['frames']!=base['clock']['frames']):
                        row['clock_mismatch']=True
                own=ref is None
                if own:
                    ref=row['seals']
                frames=row['frames']
                counts=row['counts']
                row['matches']=(row['seals']==ref and not row.get('clock_mismatch') and row['input_sha']==digest and
                    row['binding']['affinity']==[1,2] and row['sampler']==[0] and
                    frames==counts['full_frames']==counts['relation_frames']==counts['dacf_frames']
                    and counts['dacf_edges']==frames-1 and row['pages']['closed']
                    and row['pages']['pairs_done']==row['pages']['pairs_planned']
                    and bool(r['d1'].get('compact'))==packet)
                row['reference']='own only' if own else 'frozen' if case!='381' else 'check prior completion'
        with (dest/'rows.jsonl').open('a') as f:
            print(json.dumps(row,separators=(',',':'),allow_nan=False),file=f)
        if proc.returncode or row['status']=='failed' or row.get('matches') is False:
            raise RuntimeError('failure or seal mismatch')
        if row['status']!='complete' and case!='381':
            raise RuntimeError('stopped before complete receipt')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('case',choices=[*NAMES,'control'])
    parser.add_argument('plan',choices=PLANS)
    args=parser.parse_args()
    try:
        run(args.root.resolve(),args.case,args.plan)
    except (FileNotFoundError,ValueError) as e:
        print(json.dumps(dict(case=args.case,status='BLOCKED',reason=str(e) if not isinstance(e,FileNotFoundError) else 'missing input or prerequisite')))
        sys.exit(3)
