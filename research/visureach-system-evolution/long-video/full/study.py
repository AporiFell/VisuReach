"""Full-support experiments: all measurements and verification are live."""
import json, os, re, time, signal, sys, tempfile, subprocess, resource
from hashlib import sha256,file_digest
from pathlib import Path
from unittest.mock import patch
import psutil
D=Path(__file__).resolve().parent
V=D.parents[1]; U=V/'uro-03'
sys.path[:0]=[str(U),str(V/'aks-l-qcsf6')]
def wire(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def cost():
    t=resource.getrusage(resource.RUSAGE_SELF); u=resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(wall=time.monotonic(),cpu=t.ru_utime+t.ru_stime+u.ru_utime+u.ru_stime,
                **{k:int(v) for k,v in (s.split(':') for s in Path('/proc/self/io').read_text().splitlines())})
def delta(t):
    return {k:v-t[k] for k,v in cost().items()}
def scan(path,mode,**kwargs):
    sys.path.insert(0,os.environ['Q5_EW'])
    import evidenweft_runtime.indexing as ew
    t=cost()
    s,c=ew.probe_source(path)
    probe=delta(t)
    assert s['sha256']==kwargs['digest']
    n=len(c); t=cost()
    if mode=='decode':
        got=sum(1 for bgr in ew.raster_stream(path,(320,round(s['height']*320/s['width'])),n))
        assert got==n
        return dict(stream=s,probe=probe,operation=delta(t),raster_count=got)
    r=ew.low_level_scan(path,s,c)
    op=delta(t)
    assert r['frames']==c and r['raster_count']==n and len(r['edges'])==n-1
    checksum=sha256()
    for i,e in enumerate(r['edges']):
        assert e['source_indices']==[i,i+1] and e['pts']==[c[i]['pts'],c[i+1]['pts']]
        checksum.update(wire(e))
    return dict(stream=s,probe=probe,operation=op,raster_count=n,edges=n-1,edge_sha256=checksum.hexdigest())
def worker(packet):
    logs=[]; start=subprocess.Popen.__init__; src=Path(packet['path'])
    def observe(self,args,*rest,**kw):
        if isinstance(args,(list,tuple)) and Path(args[0]).name=='ffmpeg' and 'rawvideo' in args and '-i' in args and str(args[args.index('-i')+1])==str(src):
            log=Path.cwd()/f'decode-{len(logs)}.log'
            lane='legacy-index' if '-/filter:v' in args else 'roi-rgb' if '-frames:v' in args else 'global-bgr'
            logs.append((log,lane,args[args.index('-threads')+1] if '-threads' in args and args.index('-threads')<args.index('-i') else 'auto'))
            kw['env']=dict(kw.get('env') or os.environ,FFREPORT=f'file={log}:level=40')
        return start(self,args,*rest,**kw)
    t=cost()
    with patch.object(subprocess.Popen,'__init__',observe):
        if packet['mode'] in ('decode','dacf'):
            out=scan(**packet)
        else:
            from chain import integrated
            out=integrated(**packet)
    out['task']=delta(t)
    out['legs']=[]
    for log,lane,threads in logs:
        s=log.read_text()
        m=re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',s)
        n=re.search(r'Output stream #0:0 \(video\): (\d+) frames encoded',s)
        assert m and n and int(m[3])==0,s[-1000:]
        out['legs'].append(dict(lane=lane,packets=int(m[1]),decoded=int(m[2]),emitted=int(n[1]),decoder_threads=threads))
    if 'raster_count' in out:
        one,=out['legs']
        assert one['decoded']==one['emitted']==out['raster_count']
    return out
def run(packet,seconds):
    with open(packet['path'],'rb') as inp: assert file_digest(inp,'sha256').hexdigest()==packet['digest']
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,TMPDIR=tmp)
        pressure=os.getloadavg()
        wait=psutil.cpu_times().iowait
        t=cost()
        with open(Path(tmp)/'result','wb') as target,open(Path(tmp)/'err','wb') as err:
            proc=subprocess.Popen([sys.executable,'-B',__file__,'child',json.dumps(packet)],stdout=target,stderr=err,start_new_session=True,cwd=tmp,env=env)
            p=psutil.Process(proc.pid); rss=nt=nj=0; reason=None; seen=set()
            while proc.poll() is None:
                current=jobs=0
                try:
                    for j in [p]+p.children(recursive=True):
                        with j.oneshot():
                            current+=j.memory_info().rss
                            if j.name()=='ffmpeg':
                                nt=max(nt,j.num_threads());jobs+=1;seen.add(j.pid)
                except psutil.Error:pass
                rss=max(current,rss); nj=max(nj,jobs)
                if rss>3400*2**20 or time.monotonic()-t['wall']>seconds:
                    reason='rss' if rss>3400*2**20 else 'wall'
                    os.killpg(proc.pid,signal.SIGKILL);proc.wait();break
                time.sleep(.035)
        stats=delta(t)
        r=dict(video=Path(packet['path']).stem,mode=packet['mode'],load=pressure,system_iowait_delta=psutil.cpu_times().iowait-wait,
               launch_wall=stats['wall'],cpu_with_monitor=stats['cpu'],tree_peak_rss=rss,
               ffmpeg_max_threads=nt,peak_ffmpeg_workers=nj,ffmpeg_pids_seen=len(seen),status='complete')
        if reason:
            r.update(status='stopped',cause=reason,deadline=seconds,rss_cap_mib=3400,last_stage=(Path(tmp)/'stage').read_text() if (Path(tmp)/'stage').exists() else None)
            r['completed_stages']=json.loads((Path(tmp)/'stages.json').read_bytes()) if (Path(tmp)/'stages.json').exists() else []
            r['traversal_logs']=[]
            for log in sorted(Path(tmp).glob('decode-*.log')):
                text=log.read_text()
                m=re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',text)
                n=re.search(r'Output stream #0:0 \(video\): (\d+) frames encoded',text)
                r['traversal_logs'].append(dict(completed_decode=bool(m and n),decoded=int(m[2]) if m else None,emitted=int(n[1]) if n else None))
        elif proc.returncode:
            raise RuntimeError((Path(tmp)/'err').read_text()[-4000:])
        else:r.update(json.loads((Path(tmp)/'result').read_bytes()))
        return r
def save(out,r):
    with open(out,'ab') as f:f.write(wire(r)+b'\n')
    print(r['video'],r['mode'],r['status'],round(r['launch_wall'],3),r['tree_peak_rss']//2**20,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='child':print(json.dumps(worker(json.loads(sys.argv[2]))))
    else:
        media,out,*names=sys.argv[1:]
        for name in names:
            digest=json.loads((U/'academic/videomme_media_hashes.json').read_bytes())['sha256'][name]
            for i,m in enumerate(['decode','dacf','dacf','decode']):
                r=run(dict(mode=m,path=str(Path(media).resolve()/(name+'.mp4')),digest=digest),180)
                save(out,dict(order=i,**r))
                if r['status']!='complete':break
