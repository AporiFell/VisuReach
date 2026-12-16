"""Use the prior study's FFREPORT monitor with this request and timeout receipts."""
from pathlib import Path
import sys, os, json, time, tempfile, subprocess, psutil, signal, re
from hashlib import file_digest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'long-video/full'))
import study
from study import cost, delta

def worker(packet):
    import chain, request
    chain.integrated=request.integrated
    return study.worker(packet)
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
            if (Path(tmp)/'checked.json').exists():
                r['verified_before_audit']=json.loads((Path(tmp)/'checked.json').read_bytes())
            r['traversal_logs']=[]
            r["pages"]=json.loads((Path(tmp)/"pages.json").read_bytes()) if (Path(tmp)/"pages.json").exists() else {}
            for log in sorted(Path(tmp).glob('decode-*.log')):
                text=log.read_text()
                m=re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',text)
                n=re.search(r'Output stream #0:0 \(video\): (\d+) frames encoded',text)
                r['traversal_logs'].append(dict(completed_decode=bool(m and n),decoded=int(m[2]) if m else None,emitted=int(n[1]) if n else None))
        elif proc.returncode:
            message=(Path(tmp)/'err').read_text()[-4000:]
            print(message,file=sys.stderr)
            r.update(status='failed',cause='worker',exit_code=proc.returncode)
            for fname in ('checked','stages','pages','audit-returned'):
                f=Path(tmp)/(fname+'.json')
                if f.exists():
                    r[fname]=json.loads(f.read_bytes())
        else:r.update(json.loads((Path(tmp)/'result').read_bytes()))
        return r
if __name__=='__main__':print(json.dumps(worker(json.loads(sys.argv[2]))))
