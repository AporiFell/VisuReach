"""Natural #644: scan + exact gray prep, two compatible consumptions, no relationship roots."""
from contextlib import contextmanager
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import fcntl, json, os, psutil, re, signal, subprocess as sp, sys, tempfile,time
from trials10 import media,snapshots
from study import cost, delta, wire
from run10 import bind

MODES=('separate','shared')
MAX_RSS=3400*2**20
def work(src,h,mode):
    import cv2
    from evidenweft_runtime import indexing as ew
    t0=cost()
    ops=Counter()
    s,c=ew.probe_source(src)
    if s['sha256']!=h or len(c)!=76185 or s['time_base']!='1/12800':
        raise ValueError('frozen Video-MME member changed')
    clock={k:s[k] for k in ('sha256','time_base','start','end','source_frame_count','width','height')}
    clock['ordered_sha']=sha256(wire([(x['frame'],x['pts'])for x in c])).hexdigest()
    clock_probe=delta(t0)
    n=len(c); width=320;height=max(8,round(s['height']*width/s['width']))
    raster=ew.raster_stream
    times={}
    h2=sha256(); h2.update(wire([h,0,s['time_base'],[width,height],'bgr24','COLOR_BGR2GRAY']))
    def consume(im):
        if tuple(im.shape)!=(height,width,3) or im.dtype!= 'uint8':
            raise ValueError('different raster dimensions/format')
        row=c[ops['relation_gray_inputs']]
        # Same gray kernel and order as the relation prep; full source buffer is
        # not kept because this probe only fingerprints its inputs, not roots.
        g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
        h2.update(wire([row['frame'],row['pts']]))
        h2.update(g) # bytewise without .tobytes() duplicate
        ops['relation_gray_inputs']+=1
        ops['gray_payload_bytes']+=g.nbytes
    def shared(path,size,expected):
        if path!=src or size!=(width,height) or expected!=n:
            raise ValueError('shared consumer recipe not identical')
        for im in raster(path,size,expected):
            ops['bgr_forwarded_to_dacf']+=1
            ops['lease_borrowed_frames']+=1
            consume(im)
            yield im
    start=cost()
    if mode=='shared':
        with patch.object(ew,'raster_stream',shared):r=ew.low_level_scan(src,s,c)
        times['combined_scan_gray_preparation']=delta(start)
    else:
        r=ew.low_level_scan(src,s,c)
        times['dacf_scan']=delta(start)
        start=cost()
        for im in raster(src,(width,height),n):consume(im)
        times['separate_gray_preparation']=delta(start)
        ops['bgr_forwarded_to_dacf']=r['raster_count']
    if r['raster_count']!=n or r['frames']!=c or len(r['edges'])!=n-1 or ops['relation_gray_inputs']!=n:
        raise ValueError('incomplete scan or gray support')
    dig=sha256()
    for j,row in enumerate(r['edges']):
        if row['source_indices']!=[j,j+1] or row['pts']!=[c[j]['pts'],c[j+1]['pts']]:
            raise ValueError('DACF support or exact PTS changed')
        dig.update(wire(row))
    return dict(clock=clock,clock_probe=clock_probe,phases=times,dacf_edges=n-1,counts=dict(ops),
                result_seals=dict(dacf_ordered_edges=dig.hexdigest(),relationship_gray_input=h2.hexdigest()),
                proof_count=0,relationship_roots_run=0,gray_scope='full support, inputs only',
                maximum_per_frame_shared_handoff_bytes=width*height*3 if mode=='shared' else 0,
                explicit_shared_bgr_copy_bytes=0,task=delta(t0))

def child(packet):
    bind()
    calls=[]; begin=sp.Popen.__init__
    src=Path(packet['src'])
    def observe(self,args,*a,**kw):
        if (isinstance(args,(list,tuple)) and Path(args[0]).name=='ffmpeg'
              and 'rawvideo' in args and '-i' in args and str(args[args.index('-i')+1])==str(src)):
            path=Path.cwd()/f'decoder-{len(calls)}.log';calls.append(path)
            kw['env']=dict(kw.get('env') or os.environ,FFREPORT=f'file={path}:level=40')
        return begin(self,args,*a,**kw)
    with patch.object(sp.Popen,'__init__',observe):q=work(src,packet['digest'],packet['mode'])
    legs=[]
    for x in calls:
        s=x.read_text()
        m=re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',s)
        n=re.search(r'Output stream #0:0 \(video\): (\d+) frames encoded',s)
        if not m or not n or int(m[3]):raise ValueError('raw decoder count unavailable or decode error')
        legs.append(dict(packets=int(m[1]),decoded=int(m[2]),emitted=int(n[1]),decoder_threads_config=1))
    expect=2 if packet['mode']=='separate' else 1
    assert len(legs)==expect and all(z['decoded']==z['emitted']==q['clock']['source_frame_count']for z in legs)
    return dict(**q,decoder_legs=legs,physical_decodes=sum(x['decoded']for x in legs),
                physical_outputs=sum(x['emitted']for x in legs))

@contextmanager
def pin_monitor():
    cpus=os.sched_getaffinity(0)
    os.sched_setaffinity(0,{0})
    try:yield
    finally:os.sched_setaffinity(0,cpus)

def run(path,digest,mode,limit=240):
    # Preflight expected archive member identity before each distinct arm.
    with path.open('rb') as f:
        from hashlib import file_digest
        assert file_digest(f,'sha256').hexdigest()==digest
    before=snapshots()
    if not {0,1,2,3,4}<=set(before['affinity']) or before['MemAvailable']<4<<30 or before['free']<4<<30 or before['fs'] in ('ramfs','tmpfs'):
        raise ValueError('4GiB working/scratch headroom and reviewed CPU set required')
    if before['memory_max'] not in (None,'max') and int(before['memory_max'])-int(before['memory_current'])<4<<30:
        raise ValueError('cgroup memory headroom')
    if before['cpu_max'] is not None:
        a,b=before['cpu_max'].split()
        if a!='max' and int(a)<int(b):raise ValueError('insufficient CPU quota')
    with pin_monitor(), tempfile.TemporaryDirectory() as d:
        temp=Path(d)
        kwargs=dict(src=str(path),digest=digest,mode=mode)
        with (temp/'stdout').open('wb')as stdout,(temp/'stderr').open('wb')as stderr:
            baseline=cost()
            p=sp.Popen(['taskset','-c','1,2,3,4',sys.executable,'-B',__file__,'child',json.dumps(kwargs)],
                        stdout=stdout,stderr=stderr,cwd=d,env=dict(os.environ,TMPDIR=d),start_new_session=True)
            head=psutil.Process(p.pid); reason=None
            peaks=Counter();npss=0;next_pss=0
            while p.poll() is None:
                now=time.monotonic()
                full=now>=next_pss
                if full:next_pss=now+2
                cur=Counter(); incomplete=False
                try:procs=[head]+head.children(recursive=True)
                except psutil.Error:procs=[];incomplete=True
                for proc in procs:
                    try:
                        m=proc.memory_full_info() if full else proc.memory_info()
                        cur['rss']+=m.rss
                        cur['threads']+=proc.num_threads()
                        if full:cur.update(pss=m.pss,uss=m.uss)
                        if proc.name()=='ffmpeg':cur['ffmpeg_parallel_processes']+=1
                    except (psutil.Error,OSError):incomplete=True
                for name,v in cur.items():
                    if (name not in ('pss','uss') or not incomplete) and v>peaks[name]:peaks[name]=v
                if full and not incomplete:npss+=1
                if cur['rss']>MAX_RSS or now-baseline['wall']>=limit:
                    reason='rss' if cur['rss']>MAX_RSS else 'wall'
                    try:os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    p.wait();break
                time.sleep(.12)
        run_cost=delta(baseline)
        base=dict(case='644',mode=mode,deadline=limit,rss_soft_limit_bytes=MAX_RSS,
                  launch_cost=run_cost,before=before,after=snapshots(),worker_cpu_set=[1,2,3,4],monitor_cpu_set=sorted(os.sched_getaffinity(0)),
                  peaks=dict(peaks),pss_samples=npss,reason=reason,source_sha=digest)
        if reason:return dict(**base,status='stopped')
        if p.returncode:
            print((temp/'stderr').read_text(errors='replace')[-2500:],file=sys.stderr)
            return dict(**base,status='failed')
        return dict(**base,status='complete',stage=json.loads((temp/'stdout').read_bytes()))

def main(root,out):
    path,h=media(Path(root),'644')
    with (Path(os.environ['TMPDIR'])/'uro10-slot.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        compare(path,h,out)

def compare(path,h,out):
    first=None
    for mode in MODES:
        row=run(path,h,mode)
        if row['status']=='complete':
            current=row['stage']
            if first is not None:
                row['matches_separate']=(current['clock']==first['clock'] and current['result_seals']==first['result_seals']
                                         and first['physical_decodes']==2*current['physical_decodes'])
            first=current
        with Path(out).open('a')as f:print(json.dumps(row,separators=(',',':'),allow_nan=False),file=f)
        print(mode,row['status'],round(row['launch_cost']['wall'],3),flush=True)
        if row['status']!='complete':break
        if row.get('matches_separate') is False:raise ValueError('stage support or output parity mismatch')
if __name__=='__main__':
    if sys.argv[1]=='child':
        print(json.dumps(child(json.loads(sys.argv[2])),separators=(',',':'),allow_nan=False))
    else:main(*sys.argv[1:])
