"""Video-MME intact-media early-window audit using the URO-03 artifact store.

Sparse BGR/RGB reuse is not inferred here. RGB first 21 native decoder outputs
are used as analysis-only rasters with exact PTS/ordinal, fixed recipe and cap.
"""
import argparse
from contextlib import ExitStack
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import platform
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from artifacts.contract import CacheKey, Identity, Scope, Store

N=21
# Each window uses a complete contiguous ordinal support, local only.
WINDOWS=(tuple(range(0,13)),tuple(range(8,21)))
CAP=96<<20
FRAME=re.compile(rb'Parsed_showinfo_0[^\n]*? n:\s*(\d+) pts:\s*(-?\d+)')

def stamp(p):
    s=p.stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def digest(p):
    with p.open('rb') as f: return file_digest(f,'sha256').hexdigest()

def ffmpeg(args, limit=90):
    return subprocess.run(args, capture_output=True,check=True,timeout=limit)

def stream_info(p):
    prog=shutil.which('ffprobe')
    data=json.loads(ffmpeg([prog,'-v','error','-protocol_whitelist','file','-select_streams','v:0',
        '-show_entries','stream=index,time_base,width,height,codec_name,pix_fmt,color_range,color_space,color_transfer,color_primaries,chromaloc:stream_side_data=rotation',
        '-of','json',p]).stdout)
    s,=data['streams']
    if s.get('index')!=0 or any(i.get('rotation') for i in s.get('side_data_list',[])):
        raise ValueError('unsupported media stream or rotation')
    if s['width']*s['height']*3*N>128<<20:
        raise ValueError('analysis work cap; no output asserted')
    return s

def decode(exe,p,s,wanted):
    select='+'.join(f'eq(n\\,{i})' for i in wanted)
    r=ffmpeg([exe,'-hide_banner','-nostdin','-nostats','-v','info','-xerror','-copyts','-threads','1',
        '-filter_threads','1','-noautorotate','-protocol_whitelist','file','-i',p,'-map','0:0',
        '-vf','showinfo=checksum=0,select='+select+',format=rgb24','-frames:v',str(len(wanted)),
        '-fps_mode','passthrough','-f','rawvideo','-'])
    time_base=re.findall(rb'config in time_base: (\d+/\d+)',r.stderr)
    if not time_base or time_base[0].decode()!=s['time_base']:
        raise ValueError('filter clock mismatch')
    walked=[tuple(map(int,x)) for x in FRAME.findall(r.stderr)]
    if not (len(walked)>wanted[-1] and all(i==j for j,(i,_) in enumerate(walked))
            and all(p0<p1 for (_,p0),(_,p1) in zip(walked,walked[1:]))):
        raise ValueError('unexpected presentation PTS or count')
    stride=s['width']*s['height']*3
    if len(r.stdout)!=stride*len(wanted):
        raise ValueError('nonuniform frame shape')
    return {i:(walked[i][1],r.stdout[stride*j:stride*(j+1)])
            for j,i in enumerate(wanted)},len(walked)

def study(p,expected,cap):
    p=p.resolve(strict=True); source=(expected,stamp(p))
    if digest(p)!=expected: raise ValueError('input revision mismatch')
    exe=Path(shutil.which('ffmpeg')).resolve()
    executable=stamp(exe)
    version=sha256(ffmpeg([exe,'-version']).stdout).hexdigest()
    s=stream_info(p)
    recipe=('ffmpeg:native-rgb',version,executable,'decode-from-zero:select:threads1:noautorotate:passthrough',
            json.dumps(s,sort_keys=True,separators=(',',':')))
    revision=(source,0,s['time_base'])
    scope=Scope('video-mme-resource-window','whole:stream0:v1',revision)
    store=Store(scope,cap,lambda: stamp(p)==source[1] and stamp(exe)==executable)
    address,rows,walked,emitted,starts={},[],0,0,0
    try:
        for idx,wanted in enumerate(WINDOWS):
            data,missing={},[]
            def key(i,pts):
                return CacheKey(Identity('native-analysis-rgb',revision,((i,pts),),recipe),'one-rgb-plane-v1')
            with ExitStack() as pins:
                for i in wanted:
                    k=key(i,address[i]) if i in address else None
                    planes=pins.enter_context(store.borrow(scope,k,'window-'+str(idx))) if k else None
                    if planes is None: missing.append(i)
                    else:
                        data[i]=(address[i],planes[0])
                produced,count=decode(exe,p,s,missing) if missing else ({},0)
                data.update(produced)
                for i,(pts,rgb) in produced.items():
                    if i in address and pts!=address[i]:
                        raise ValueError('PTS changed across decoding')
                    address[i]=pts
                    store.put(scope,key(i,pts),(rgb,),producer='native-decoder')
                rows.append([(i,data[i][0],sha256(data[i][1]).hexdigest()) for i in wanted])
                emitted+=len(missing);walked+=count;starts+=int(bool(missing))
        if digest(p)!=expected or stamp(p)!=source[1] or stamp(exe)!=executable:
            raise ValueError('unusable revision')
    finally:
        store.close()
    assert store.payload==0 and not store.pins
    return dict(source_sha256=expected,resolution=[s['width'],s['height']],time_base=s['time_base'],
             outputs_sha256=sha256(json.dumps(rows).encode()).hexdigest(), pts_rows=[[x[:2] for x in r] for r in rows],
             analyzed_support=sum(map(len,WINDOWS)),returned_rasters=emitted,filter_walked=walked,
             decode_starts=starts,store=dict(store.stats),cap=cap,
             evidence_disclosed=0,qa_answers=0,process_starts=starts+2)

def pair(p,known,cap):
    import psutil
    t=time.perf_counter()
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    with tempfile.TemporaryFile() as f:
        ch=subprocess.Popen([sys.executable,'-B',__file__,'--worker',str(p),known,str(cap)],
                            stdout=f,start_new_session=True)
        peak=0
        root=psutil.Process(ch.pid)
        while ch.poll() is None:
            try:
                rss=0
                for proc in [root,*root.children(recursive=True)]:
                    try: rss+=proc.memory_info().rss
                    except psutil.NoSuchProcess: pass
                peak=max(peak,rss)
            except psutil.NoSuchProcess:
                pass
            time.sleep(.01)
        f.seek(0)
        row = json.load(f) if not ch.returncode else {'blocked':'incompatible stream or decode failure'}
    elapsed=time.perf_counter()-t
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(row,wall_s=elapsed,cpu_s=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,
                peak_sampled_rss_mib=peak/2**20)

def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',nargs=3)
    p.add_argument('--media',type=Path);p.add_argument('--out',type=Path);a=p.parse_args()
    if a.worker:
        path,digest,cap=a.worker
        print(json.dumps(study(Path(path),digest,int(cap))));return
    sample=json.loads((HERE/'videomme_sample.json').read_text())['selection']
    sha=json.loads((HERE/'videomme_media_hashes.json').read_text())['sha256']
    data=dict(scope='intact Video-MME first-window RGB resource audit, not QA nor Q6 complete request',
              python=platform.python_version(),cap=CAP,windows=WINDOWS,rows=[])
    for i,x in enumerate(sample):
        m=x['media_id'];path=a.media/f'{m}.mp4'
        row=dict(video_id=x['video_id'],media_id=m,duration=x['duration'])
        if m not in sha or not path.is_file():
            row['blocked']='verified local member unavailable; not replaced'
        else:
            arms=[0,CAP] if i%2==0 else [CAP,0]
            outcomes=[pair(path,sha[m],c) for c in arms]
            row['arms']=outcomes
            if all('outputs_sha256' in t for t in outcomes):
                assert outcomes[0]['outputs_sha256']==outcomes[1]['outputs_sha256'],m
                row['exact']=True
        data['rows'].append(row)
        a.out.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
        print(m,row.get('exact'),flush=True)

if __name__=='__main__':
    main()
