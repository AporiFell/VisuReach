"""Exact P0 admission, serial natural request arm runner and sanitized receipt checks."""
import argparse, fcntl, json, os, psutil, shutil, subprocess as sp, sys, time
from pathlib import Path
from hashlib import file_digest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'uro-08'))
sys.path.insert(0,str(HERE.parent/'uro-09'))
from matrix import linux
from series8 import NAMES, SEAL, media
from trials import extract, signature
from review import redact

CAPS = {'joint':('joint','off','','none',1,1),
        'U6-A':('A','joint','','none',1,1),
        'A1':('A','joint','scaled','none',1,2),
        'A2':('A','joint','scaled','none',2,2),
        'A4':('A','joint','scaled','none',4,2),
        'A1-hot':('A','joint','scaled','bgr',1,2),
        'A2-hot':('A','joint','scaled','bgr',2,2),
        'A4-hot':('A','joint','scaled','bgr',4,2),
        'A2-visual':('A','joint','scaled','visual',2,2),
        '381-C':('C','joint','two spatial reuse','none',2,2)}
REFERENCE_FILE=HERE.parent/'uro-06/results/298-U5-replay.json'
REA=json.loads(REFERENCE_FILE.read_bytes())['request']
REF=redact(signature(REA))

def snapshots():
    d=linux()
    p=Path('/proc/vmstat')
    want={'pgfault','pgmajfault','pgpgin','pgpgout','pswpin','pswpout','oom_kill'}
    if p.is_file():
        d['host_vmstat']={k:int(v) for s in p.read_text().splitlines() for k,v in [s.split()] if k in want}
    else:d['host_vmstat']=None
    return d

def only_media(root):
    for k in NAMES:
        try:
            p,h=media(root,k)
            yield dict(case=k,status='MATCHED',sha256=h,length=p.stat().st_size)
        except (FileNotFoundError,ValueError) as err:
            yield dict(case=k,status='BLOCKED',sha256=SEAL[NAMES[k]],reason=str(err))

def sample_record(raw, arm, case, h):
    r=dict(status=raw['status'],cause=raw['cause'],stage=raw['stage'],wall=raw['supervisor']['wall'],
           cpu=raw['supervisor']['children_user']+raw['supervisor']['children_sys'],
           monitor_cpu=raw['supervisor']['self_user']+raw['supervisor']['self_sys'],
           source_sha=h,frames=raw['frames'],preflight_pass=True,
           tree_peak={k:raw['peaks'].get(k,{}).get(k) for k in ('rss','pss','uss')},
           disk_peak_bytes=max([0]+[d['allocated']for d in raw['disk_peaks'].values()]),
           phases=raw['completed_stages'],worker_cpu_set=raw['worker_affinity'],sampler_cpu_set=raw['sampler_affinity'],
           disk=raw['disk_peaks'],ffmpeg_process_peak_threads=raw['peaks']['threads_max'],
           process_tree_sample_period=raw['sample_period_s'],pss_period=raw['pss_period_s'],
           phase_pss={k:v.get('pss',{}).get('pss') for k,v in raw['phase_peaks'].items()},
           ready_proof=raw.get('verified_before_audit',raw.get('checked_original')),
           inner_host_load_at_start=raw.get('load_at_start'),host_iowait_s=raw.get('system_iowait_delta'),
           private_worker_access_via_receipt=raw['status']=='complete')
    if raw['status']!='complete':
        r['censored_progress']=raw['pages']
        return r
    v=raw['request']; raw_pages=v['pages']; count=v['measurement']; n=raw['frames']
    seal=redact(signature(v))
    assert raw['input_sha']==h and n==count['full_frames']==count['relation_frames']==count['dacf_frames']
    assert count['dacf_edges']==n-1 and raw_pages['closed'] and raw_pages['pairs_planned']==raw_pages['pairs_done']
    assert v['mcp']['originals']==1 and v['mcp']['decoded'][-1]['seconds'] is None and v['mcp']['decoded'][-1]['encoded']==1
    assert v['verification']['pts']==v['attestation']['pts'] and v['verification']['sha256_rgb']==v['attestation']['rgb']
    assert 'png_hit' not in v['mcp']['starts']
    assert v['binding']['affinity']==[1,2,3,4] and raw['sampler_affinity']==[0]
    if case=='298':
        assert v['clock']['raw_sha']==REA['clock']['raw_sha'] and v['clock']['frames']==REA['clock']['frames']
        # Compare historical exact seals. Report exact file/hash differences
        # rather than silently omitting any semantic or evidence field.
        r['matches_frozen']=seal==REF
        if not r['matches_frozen']:
            r['different_checks']=[k for k,b in REF['checks'].items() if seal['checks'].get(k)!=b]
            r['different_fields']=[k for k in REF if seal[k]!=REF[k]]
    dd=dict(v['d1'])
    decodes=v['legs']
    assert all(z['decoded']>=z['emitted'] for z in decodes)
    m=v['mcp']; u10=dd.get('u10',{}); p=u10.get('lease',{}).get('physical',{})
    if u10:
        led=dd['results']
        assert led['submitted']==led['consumed']==count['full_windows']
        assert led['joined']==1 and not led['bytes'] and not led['active'] and not led['ready']
        assert led['active_peak']<=u10['slots'] and dd['inflight_rgb_peak']<=dd['rgb_limit']
        if u10['policy']!='none':
            assert u10['lease']['released'] and p['global_hits']==n and p['global_supported']==2*n
        if u10['policy']=='visual':
            assert p['roi_hits']>0 and p['roi_supported']==p['roi_emitted']+p['roi_hits']
    # Only act on aggregate counts and exact hashes, not source images, paths,
    # source receipts or individually identifying media timestamps.
    r.update(seals=seal,task=v['task'],full_counts={k:b for k,b in count.items() if not k.endswith('_ns')},
             roi_counts=[{k:z[k] for k in ('frames','dimensions','emitted')}for z in v['local']],
             details={k:v['details'][k] for k in ('dimensions','relation_rows','spatial','plans')},
             reported_roi_scope=sum(w['frames']for w in v['local']),
             analysis_ffmpeg_legs=decodes,
             analysis_ffmpeg_decoded=sum(z['decoded'] for z in decodes),
             analysis_ffmpeg_emitted=sum(z['emitted'] for z in decodes),
             original_decoded=sum(z['decoded'] for z in m['decoded'][:-1]),
             independent_verifier_decoded=m['decoded'][-1]['decoded'],
             full_verified=True,d1=dd,relation_stats=raw_pages,
             relation_native_summary={'selected':{k:x for k,x in v['lifecycle'].items()
                                       if k.endswith(('_wall','_cpu','bytes')) or k.startswith(('endpoint_',))}},
             input_clock_sha=v['clock']['raw_sha'])
    return r

def run(material,work,out,case,arms,deadline,hold=None):
    work=work.resolve()
    if work.is_relative_to(HERE.parents[2]):
        raise ValueError('private worker state must be outside Git')
    path,digest=media(material,case)
    work.mkdir(exist_ok=True,mode=0o700)
    guard=(Path(os.environ['TMPDIR'])/'uro10-slot.lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for arm in arms:
        t0=time.monotonic()
        while hold is not None and hold.exists():
            time.sleep(0.5)
        reservation_wait=time.monotonic()-t0 if hold is not None else None
        mode,d1,opt,policy,slots,budget=CAPS[arm]
        if case=='381' and deadline!=510:
            raise ValueError('381 fixed comparison must have 510 second envelope')
        if case not in ('298','381') or case=='381' and arm not in ('joint','381-C'):
            raise ValueError('stage or admission not reviewed')
        pre=snapshots()
        if (not {0,1,2,3,4}<=set(pre['affinity']) or pre['fs'] in ('tmpfs','ramfs')
                or pre['free']<((4 if case=='298' else 12)<<30) or pre['MemAvailable']<4<<30):
            raise ValueError('incompatible host or insufficient headroom')
        q=pre['cpu_max']
        if q is not None:
            a,b=q.split()
            if a!='max' and int(a)<slots*int(b):raise ValueError('CPU quota below slot count')
        if pre['memory_max'] not in (None,'max') and int(pre['memory_max'])-int(pre['memory_current'])<4<<30:
            raise ValueError('cgroup memory headroom')
        env=dict(os.environ,URO6_D1=d1,U7=opt,U10_SLOTS=str(slots),U10_BUDGET=str(budget),U10_RESIDENCY=policy)
        i=len(list(work.glob('*.json')))
        raw=work/f'{i:02d}.json'
        date=time.time_ns()
        path_runner=HERE.parent/'uro-08/run8.py' if arm=='381-C' else HERE/'run10.py'
        if arm=='381-C':env['PACKET8']='1'
        code=sp.run(['taskset','-c','0',sys.executable,'-B',str(path_runner),str(path),str(raw),
                     '--cpu','1,2,3,4','--seconds',str(deadline),'--mode',mode],env=env).returncode
        q=dict(case=case,i=i,arm=arm,deadline=deadline,before=pre,after=snapshots(),start_ns=date,end_ns=time.time_ns(),exit=code,reservation_wait_s=reservation_wait)
        if raw.is_file():
            q.update(sample_record(json.loads(raw.read_bytes()),arm,case,digest))
        else:q.update(status='failed',reason='no supervisor receipt')
        with out.open('a') as f:print(json.dumps(q,separators=(',',':'),allow_nan=False),file=f)
        if (code or q['status']=='failed' or q.get('matches_frozen') is False
                or q['status']!='complete' and case=='298'):
            raise RuntimeError('stop on incomplete or mismatched native request')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('media',type=Path)
    p.add_argument('--work',type=Path);p.add_argument('--out',type=Path)
    p.add_argument('--case',choices=NAMES,default='298')
    p.add_argument('--arms',nargs='+',choices=CAPS)
    p.add_argument('--seconds',type=int,default=660)
    p.add_argument('--hold',type=Path,help='optional private inter-arm reservation file; presence delays the NEXT arm only')
    q=p.parse_args()
    if not q.arms:
        for row in only_media(q.media):print(json.dumps(row,allow_nan=False))
    else:run(q.media.resolve(),q.work,q.out,q.case,q.arms,q.seconds,q.hold)
