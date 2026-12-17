"""Serial forward/reverse frontier with private raw worker receipts and public numeric results."""
import argparse, fcntl, json, os, shutil, subprocess as sp, sys, time
from hashlib import file_digest
from pathlib import Path
import psutil
from trials import NAMES, SEAL, extract, signature
from series8 import media
from review import redact
U9_HOME=Path(__file__).resolve().parent
ARMS={
    'U5':('joint','off','',1,1),
    'U6-A':('A','joint','',1,1),
    'A-1':('A','joint','frontier',1,1),
    'A-2':('A','joint','frontier',2,1),
    'A-4':('A','joint','frontier',4,1),
    'A-2+hot':('A','joint','frontier hot',2,2),
    'A-4+hot':('A','joint','frontier hot',4,2),
}
PAIRS=[('U5','U6-A'),('A-1','A-2'),('A-2','A-4'),('A-2','A-2+hot'),('A-4','A-4+hot'),('A-2+hot','A-4+hot')]

def linux():
    def read(path):
        p=Path(path)
        return p.read_text().strip() if p.is_file() else None
    m=dict((s.split(':')[0],int(s.split()[1])*1024) for s in read('/proc/meminfo').splitlines() if s.startswith(('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'Cached:')))
    m.update(cpu_max=read('/sys/fs/cgroup/cpu.max'),cpu_stat=read('/sys/fs/cgroup/cpu.stat'),
        memory_max=read('/sys/fs/cgroup/memory.max'),memory_current=read('/sys/fs/cgroup/memory.current'),
        memory_events=read('/sys/fs/cgroup/memory.events'),memory_pressure=read('/proc/pressure/memory'),
        container_memory_pressure=read('/sys/fs/cgroup/memory.pressure'),
        cpu_pressure=read('/proc/pressure/cpu'),io_pressure=read('/proc/pressure/io'),
        cpu_steal=psutil.cpu_times().steal,load=os.getloadavg(),affinity=sorted(os.sched_getaffinity(0)),
        fs=sp.check_output(['stat','-f','-c','%T',os.environ['TMPDIR']],text=True).strip(),
        free=shutil.disk_usage(os.environ['TMPDIR']).free)
    return m

def gate_media(root):
    for case in NAMES:
        try:
            _,sha=media(root,case)
            yield dict(case=case,status='MATCHED',sha256=sha)
        except (ValueError,FileNotFoundError) as e:
            yield dict(case=case,status='BLOCKED',reason=str(e),expected_sha256=SEAL[NAMES[case]])

def metric(path):
    r=json.loads(path.read_bytes())
    if r['status']!='complete':
        return dict(status=r['status'],cause=r['cause'],last_stage=r['stage'],frames=r['frames'],
            rss=(r.get('peaks',{}).get('rss') or {}).get('rss'),progress=r['pages'],wall=r['supervisor']['wall'])
    row=extract(r)
    p=r['request']; led=p['d1']; counts=row['counts']
    assert p['semantic_status']=='UNKNOWN' and p['mcp']['originals']==1
    assert len(p['mcp']['decoded'])>=2 and p['mcp']['decoded'][-1]['encoded']==1
    assert p['mcp']['decoded'][-1]['seconds'] is None and all(x['errors']==0 for x in p['mcp']['decoded'])
    assert 'png_hit' not in p['mcp']['starts']
    assert p['attestation']['rgb']==p['verification']['sha256_rgb'] and p['attestation']['pts']==p['verification']['pts']
    assert row['frames']==counts['full_frames']==counts['relation_frames']==counts['dacf_frames']==counts['dacf_edges']+1
    assert p['pages']['closed'] and p['pages']['pairs_done']==p['pages']['pairs_planned']==counts['relation_roots']
    assert p['binding']['affinity']==[1,2,3,4] and row['sampler']==[0] and p['binding']['cv_threads']==1
    f=led.get('frontier')
    if f:
        q=led['results']
        assert q['joined']==1 and q['active']==q['ready']==q['bytes']==0
        assert q['submitted']==q['consumed']==counts['full_windows']
        assert q['active_peak']<=f['slots'] and led['inflight_peak']<=f['slots']
        assert led['inflight_rgb_peak']<=led['rgb_limit'] and q['bytes_peak']<=q['limit']
        if f['hot']:
            assert f['raster']['global_hits']==f['raster']['global_emitted']==row['frames']
            assert f['raster']['global_supported']==2*row['frames']
    num= p['legs']
    assert all(x['decoded']>=x['emitted'] and x['emitted']>0 for x in num)
    row.update(seals=redact(row['seals']),pages=p['pages'],
        uss=r['peaks']['uss']['uss'],clock_sha=p['clock']['raw_sha'],
        disk_peak=max([0]+[z['allocated'] for z in row['disk'].values()]),
        seek_attempts=p['mcp']['starts'].count('seek_attempt'),
        seek_passes=p['mcp']['starts'].count('seek_accepted'),
        verified=1,verification_decode=p['mcp']['decoded'][-1]['decoded'],
        emitted=sum(x['emitted']for x in num),decoded=sum(x['decoded']for x in num))
    # Drop accidental raw/absolute paths and opaque proof identity at publication.
    return {k:v for k,v in row.items() if k not in ('details','stages','binding')}

def run(root,fixture,out):
    if not __debug__ or root.is_relative_to(U9_HOME.parents[2]):
        raise ValueError('assertions and separate private location required')
    root.mkdir(mode=0o700)
    fd=(Path(os.environ['TMPDIR'])/'uro9.lock').open('a')
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    expected=None
    names=list(ARMS)
    for i,arm in enumerate(names+list(reversed(names))):
        mode,d1,opts,slots,ceiling=ARMS[arm]
        with fixture.open('rb') as f:digest=file_digest(f,'sha256').hexdigest()
        path=root/f'{i}.json'
        pre=linux()
        if not {0,1,2,3,4}<=set(pre['affinity']) or pre['fs'] in ('tmpfs','ramfs') or pre['MemAvailable']<4<<30 or pre['free']<4<<30:
            raise RuntimeError('incompatible host or insufficient headroom')
        begin=time.time_ns()
        e=dict(os.environ,URO6_D1=d1,U7=opts,U9_SLOTS=str(slots),U9_LOGICAL_GIB=str(ceiling))
        code=sp.run(['taskset','-c','0',sys.executable,'-B',str(U9_HOME/'run9.py'),str(fixture),str(path),'--cpu','1,2,3,4','--mode',mode,'--seconds','120'],env=e).returncode
        row=dict(i=i,arm=arm,cmd_status=code,before=pre,after=linux(),started=begin,ended=time.time_ns())
        m=metric(path) if path.exists() else dict(status='failed',cause='no receipt')
        if m['status']=='complete':
            assert digest==m['input_sha']
            ids=m['seals'],m['clock_sha']
            if expected is None:expected=ids
            m['matches']=ids==expected
        row.update(m)
        with out.open('a') as f:print(json.dumps(row,allow_nan=False,separators=(',',':')),file=f)
        if code or m['status']!='complete' or not m['matches']:
            raise RuntimeError('timing matrix stopped at '+arm)
if __name__=='__main__':
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('fixture',type=Path)
    cli.add_argument('out',type=Path)
    p=cli.parse_args();run(p.root.resolve(),p.fixture.resolve(),p.out.resolve())
