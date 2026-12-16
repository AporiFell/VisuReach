"""Paired capture and independent original RGB oracle for known-PTS workloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import signal
import subprocess
import sys
import tempfile
import time

import psutil
from inspect_live import addresses, oracle, source_digest

HERE=Path(__file__).resolve().parent
WINDOWS=(('full','stock'),('lazy','stock'),('shared','stock'),('key','stock'))
PROOFS=(('key','stock'),('key','forward'),('key','grouped'))
IOPATH=Path('/proc/stat')

def stat():
    a=list(map(int,IOPATH.read_text().splitlines()[0].split()[1:9]))
    return {'sum':sum(a),'iowait':a[4],'busy':sum(a)-a[3]-a[4]}

def prewarm(video):
    n=0
    with video.open('rb') as f:
        while chunk:=f.read(4<<20): n+=len(chunk)
    return n

def submit(job,deadline):
    n=prewarm(Path(job['path']))
    t=time.monotonic();o=stat()
    a=resource.getrusage(resource.RUSAGE_CHILDREN)
    with tempfile.TemporaryFile() as f, tempfile.TemporaryFile() as o1, tempfile.TemporaryFile() as e:
        f.write(json.dumps(job).encode());f.seek(0)
        process=subprocess.Popen([sys.executable,'-B',HERE/'inspect_live.py'],
                         stdin=f,stdout=o1,stderr=e,start_new_session=True)
        proc=psutil.Process(process.pid)
        rss=decoder_threads=ffmpeg_concurrency=wait_samples=samples=0
        ended=False
        while process.poll() is None:
            if time.monotonic()-t>deadline:
                try: os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                ended=True;break
            mem=active=0; saw_wait=False
            try:
                for item in [proc,*proc.children(recursive=True)]:
                    try:
                        mem+=item.memory_info().rss
                        name=item.name()
                        if name in {'ffmpeg','ffprobe'}:
                            active+=int(name=='ffmpeg')
                            decoder_threads=max(decoder_threads,item.num_threads())
                        saw_wait|=item.status()==psutil.STATUS_DISK_SLEEP
                    except (psutil.NoSuchProcess,psutil.AccessDenied):
                        pass
            except psutil.NoSuchProcess:
                pass
            ffmpeg_concurrency=max(ffmpeg_concurrency,active);rss=max(rss,mem)
            wait_samples+=bool(saw_wait);samples+=1
            time.sleep(.012)
        code=process.wait()
        elapsed=time.monotonic()-t;o2=stat()
        b=resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu=b.ru_stime+b.ru_utime-a.ru_stime-a.ru_utime
        norms=dict(wall_s=elapsed,cpu_s=cpu,one_core_cpu_percent=100*cpu/elapsed,
                 affinity_core_count=len(os.sched_getaffinity(0)), sampled_tree_peak_rss_bytes=rss,
                 max_sampled_ffmpeg_or_ffprobe_process_threads=decoder_threads,
                 max_sampled_concurrent_ffmpeg_processes=ffmpeg_concurrency,
                 disk_sleep_samples=wait_samples,process_tree_samples=samples,
                 host_iowait_ticks=o2['iowait']-o['iowait'],host_total_ticks=o2['sum']-o['sum'],
                 host_busy_ticks=o2['busy']-o['busy'], task_iowait_s=None,
                 ru_inblock_delta=b.ru_inblock-a.ru_inblock, prewarm_input_bytes=n)
        if code:
            e.seek(0)
            lines=e.read().decode(errors='replace').splitlines()
            suffix=next((x for x in reversed(lines) if 'Error:' in x),'worker ended')
            # Do not disclose host/private paths.
            print('failed:',suffix[:240],file=sys.stderr,flush=True)
            return dict(arm=job['arm'],proof=job['proof'],failure='deadline' if ended else 'worker_failure',
                        assessment='no complete timing result',**norms)
        o1.seek(0)
        return json.load(o1)|norms

def main():
    p=argparse.ArgumentParser();p.add_argument('--video',type=Path,required=True);p.add_argument('--sha',required=True)
    p.add_argument('--mode',choices=['opening','opening-no-full','proof','fault','small'],required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--deadline',type=int,default=235)
    p.add_argument('--repeat',type=int,default=2);a=p.parse_args()
    path=a.video.resolve(strict=True)
    assert source_digest(path)==a.sha
    raw=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                   'stream=index,width,height,nb_frames,duration,codec_name,time_base','-of','json',path])
    m,=json.loads(raw)['streams'];n=int(m['nb_frames'])
    trace=addresses(n);arms=WINDOWS
    if a.mode=='opening-no-full': arms=WINDOWS[1:]
    if a.mode in {'opening','opening-no-full'}: trace=[1,n//2,n-2]
    if a.mode=='proof': arms=PROOFS
    if a.mode=='small': trace=[1,n//2,n-2];arms=PROOFS
    if a.mode=='fault':
        trace=[n//2]; arms=(('key','stock'),('key','stock'))
    row=dict(mode=a.mode,stream=m,ids=trace,sha256=a.sha,external_oracle=False,
             paired_status='incomplete',repeats=a.repeat,process_time_limit_s=a.deadline,
             ffmpeg=subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0],
             python=platform.python_version(),cache_control='read exact source before each arm; host cache not dropped',
             rows=[])
    def save():
        tmp=a.out.with_suffix('.tmp');tmp.write_text(json.dumps(row,indent=2)+'\n');os.replace(tmp,a.out)
    for rep in range(a.repeat):
        order=range(len(arms)) if rep%2==0 else range(len(arms)-1,-1,-1)
        for i in order:
            arm,proof=arms[i]
            fault=trace[0] if a.mode=='fault' and i==1 else None
            job=dict(path=str(path),pin=a.sha,arm=arm,proof=proof,ids=trace,fault=fault)
            res=submit(job,a.deadline)|dict(repeat=rep,arm_position=i)
            row['rows'].append(res);save()
            print(a.mode,rep,arm,proof,res.get('wall_s'),res.get('failure'),flush=True)
    tested=[r for r in row['rows'] if 'failure' not in r]
    if tested:
        assert len({r['output_sha'] for r in tested})==1
        row['stream']=oracle(path,trace,tested)|m
        row['external_oracle']=True
    row['paired_status']='complete' if len(tested)==len(row['rows']) else 'partial'
    save()

if __name__=='__main__':
    main()
