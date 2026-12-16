"""Full-support DACF streaming scale and real EW parity. Run only on authorized media."""
import argparse
from collections import deque
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from queue import Queue, Full, Empty
import re
import resource
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory,TemporaryFile
from threading import Event,Thread
import time

import numpy as np
import psutil

from dacf_stream import digest,signature,scan,wire

EW='323df669bb806984e18c25b3a75756504d646491'
HERE=Path(__file__).resolve().parent

def pin():
    root=Path(os.environ['Q5_EW']).resolve(strict=True)
    def git(*args): return subprocess.check_output(['git','-C',root,*args],text=True).strip()
    if git('rev-parse','HEAD')!=EW or git('status','--porcelain','--untracked-files=all','--','evidenweft_runtime','p1'):
        raise RuntimeError('EW not exact and clean')
    sys.path.insert(0,str(root))
    from evidenweft_runtime import indexing
    return indexing

def metadata(path):
    result=subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file','-select_streams','v',
        '-show_entries','stream=index,width,height,time_base,nb_frames,duration:stream_side_data=rotation','-of','json',str(path)])
    s,=json.loads(result)['streams']
    if s['index']!=0 or any(o.get('rotation') for o in s.get('side_data_list',[])):
        raise ValueError('unsupported stream')
    return s

def exact_clock(pipe):
    for line in pipe:
        fields=dict(x.split('=',1) for x in line.decode().strip().split('|') if '=' in x)
        if 'pts' not in fields: continue
        pts=int(fields['pts']); secs=float(fields['pts_time'])
        if not np.isfinite(secs): raise ValueError('unstable clock')
        yield dict(pts=pts,seconds=secs,duration=float(fields.get('duration_time') or fields.get('pkt_duration_time') or '0'))

@contextmanager
def pipes(src,s,shape):
    w,h=shape
    tick=Queue(maxsize=8); stop=Event(); errors=deque(maxlen=4); evidence=dict(started=2)
    final={}
    show=re.compile(rb'\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:')
    base=re.compile(rb'config in time_base:\s*([0-9/]+)')
    total=re.compile(rb'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors')
    clockcmd=['ffprobe','-v','error','-threads','1','-protocol_whitelist','file','-select_streams','v:0','-show_frames',
          '-show_entries','frame=pts,pts_time,duration_time,pkt_duration_time','-of','compact=p=0:nk=0',str(src)]
    decode=['ffmpeg','-nostdin','-hide_banner','-nostats','-v','verbose','-xerror','-copyts','-threads','1',
          '-filter_threads','1','-noautorotate','-protocol_whitelist','file','-i',str(src),'-map','0:v:0',
          '-vf',f'scale={w}:{h},format=bgr24,showinfo=checksum=0','-fps_mode','passthrough','-f','rawvideo','-']
    with TemporaryFile() as clockerr:
        a=subprocess.Popen(clockcmd,stdout=subprocess.PIPE,stderr=clockerr)
        b=subprocess.Popen(decode,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        def put(value):
            while not stop.is_set():
                try: tick.put(value,timeout=.2); return
                except Full: pass
        def log():
            try:
                for line in b.stderr:
                    if m:=show.search(line): put(tuple(map(int,m.groups())))
                    elif m:=base.search(line):
                        final.setdefault('time_base',m[1].decode())
                        if m[1].decode()!=s['time_base']: raise ValueError('FFmpeg filter timebase mismatch')
                    elif m:=total.search(line):
                        final.update(packets=int(m[1]),decoded=int(m[2]),errors=int(m[3]))
                    elif b'Error' in line: errors.append(line[:200].decode(errors='replace'))
            except BaseException as e:
                final['exception']=str(e)
                b.kill()
            finally: put(None)
        t=Thread(target=log,daemon=True);t.start()
        def clocks():
            for i,c in enumerate(exact_clock(a.stdout)):
                yield dict(frame=i,**c)
            if a.wait(): raise RuntimeError('full source clock unavailable')
        def rasters():
            size=w*h*3
            for i in range(10**8):
                raw=b.stdout.read(size)
                if not raw: break
                if len(raw)!=size: raise ValueError('truncated raster')
                try: value=tick.get(timeout=30)
                except Empty as e: raise ValueError('decoder PTS channel timed out') from e
                if value is None or value[0]!=i: raise ValueError('decoder ordinal mismatch')
                yield value[1],np.frombuffer(raw,np.uint8).reshape(h,w,3)
                del raw
            t.join(timeout=30)
            if b.wait(timeout=25) or t.is_alive() or final.get('exception') or final.get('time_base')!=s['time_base']:
                raise RuntimeError('decoder or timestamp telemetry failed: '+str(errors))
            if not all(k in final for k in ('decoded','packets','errors')) or final['errors']:
                raise ValueError('missing or invalid decoder execution counter')
            evidence.update(final)
        try:
            yield clocks(),rasters(),evidence
        finally:
            stop.set()
            for proc in (a,b):
                if proc.poll() is None: proc.kill()
                proc.wait()
                if proc.stdout: proc.stdout.close()
            t.join(timeout=2)
            b.stderr.close()

def child(path,store,pin_sha,mode):
    start=time.perf_counter(); p=Path(path); sig=signature(p)
    if digest(p)!=pin_sha: raise ValueError('wrong source revision')
    ew=pin(); s=metadata(p); w,h=320,max(8,round(320*s['height']/s['width']))
    with TemporaryDirectory(dir=store) as d:
        path_out=Path(d)
        if mode=='stream':
            with pipes(p,s,(w,h)) as (clock,raster,tel):
                info=scan(clock,raster,(w,h),path_out,clock_attestation=True)
            if tel['decoded']!=info['raster_count']: raise ValueError('full decoder/raster mismatch')
            result=info|{'telemetry':tel}
        elif mode=='stock':
            stream,clock=ew.probe_source(p)
            r=ew.low_level_scan(p,stream,clock)
            pred={}
            for name,label in [('frames','frame_sha256'),('edges','edge_sha256')]:
                hsh=hashlib.sha256()
                for value in r[name]: hsh.update(wire(value)+b'\n')
                pred[label]=hsh.hexdigest()
            result=pred|dict(raster_count=r['raster_count'],edges=len(r['edges']),analysis_size=r['analysis_size'])
        else: raise ValueError('mode')
        if signature(p)!=sig or digest(p)!=pin_sha: raise ValueError('source changed')
        # Includes two full source identity reads and real receipt writes.
        return result|dict(source_sha256=pin_sha,stream=s,task_wall_s=time.perf_counter()-start,
              process_io={k:int(v) for k,v in (line.split(':') for line in Path('/proc/self/io').read_text().splitlines())})

def run(path,store,mode,timeout=480):
    start=time.monotonic(); cap=2400*2**20
    a=resource.getrusage(resource.RUSAGE_CHILDREN); sha=digest(path)
    with TemporaryFile() as out,TemporaryFile() as err:
        proc=subprocess.Popen([sys.executable,'-B',__file__,'--worker',str(path),str(store),sha,mode],
                              stdout=out,stderr=err,start_new_session=True)
        owner=psutil.Process(proc.pid); peak=0; reason=None; processes=0
        while proc.poll() is None:
            n=jobs=0
            try:
                for x in [owner,*owner.children(recursive=True)]:
                    try: n+=x.memory_info().rss;jobs+=int(x.name() in {'ffmpeg','ffprobe'})
                    except psutil.NoSuchProcess: pass
            except psutil.NoSuchProcess: pass
            peak=max(peak,n);processes=max(processes,jobs)
            if peak>cap or time.monotonic()-start>timeout:
                reason='rss_cap' if peak>cap else 'time_cap'
                try: os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                break
            time.sleep(.025)
        proc.wait()
        v=resource.getrusage(resource.RUSAGE_CHILDREN)
        metrics=dict(mode=mode,wall_s=time.monotonic()-start,
                     cpu_s=v.ru_stime+v.ru_utime-a.ru_stime-a.ru_utime,
                     tree_peak_rss_bytes=peak,peak_ffmpeg_ffprobe_workers=processes)
        if proc.returncode:
            err.seek(0); detail=err.read().decode(errors='replace').splitlines()[-4:]
            print(detail,file=sys.stderr)
            return metrics|dict(state='censored',reason=reason or 'worker_error')
        out.seek(0); return metrics|json.load(out)|dict(state='ok')

def clip(dst,seconds):
    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'testsrc2=s=160x90:r=25:d={seconds}',
                    '-c:v','libx264','-threads','1','-g','50','-preset','ultrafast','-crf','29',
                    '-pix_fmt','yuv420p','-video_track_timescale','12800',str(dst)],check=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--worker',nargs=4);p.add_argument('--disk',type=Path)
    p.add_argument('--video',type=Path,action='append',default=[]);p.add_argument('--minutes',nargs='+',type=int,default=[])
    p.add_argument('--out',type=Path);p.add_argument('--pair',action='store_true')
    x=p.parse_args()
    if x.worker:
        path,disk,sha,mode=x.worker
        print(json.dumps(child(path,disk,sha,mode)));return
    assert x.disk.is_dir() and x.out
    rows=[]
    for q in [*x.minutes,*x.video]:
        with TemporaryDirectory(dir=x.disk) as t:
            z=Path(t)
            if isinstance(q,int): path=z/'control.mp4'; clip(path,q*60)
            else: path=q
            arms=['stock','stream','stream','stock'] if x.pair else ['stream']
            for j,mode in enumerate(arms):
                row=run(path,z,mode)
                row|=dict(input_kind='generated_continuous_25fps' if isinstance(q,int) else 'intact_benchmark_media',
                        cohort=q if isinstance(q,int) else q.stem,order=j)
                if row['state']=='ok' and isinstance(q,int): assert row['raster_count']==q*60*25
                rows.append(row)
                temp=x.out.with_suffix('.tmp');temp.write_text(json.dumps(rows,indent=2)+'\n')
                os.replace(temp,x.out)
                print(row['cohort'],mode,row['state'],row.get('raster_count'),round(row['wall_s'],3),flush=True)
            if x.pair:
                group=rows[-4:]
                if all(r['state']=='ok' for r in group):
                    assert len({tuple(r[k] for k in ('source_sha256','frame_sha256','edge_sha256','raster_count','edges')) for r in group})==1,group

if __name__=='__main__':
    main()
