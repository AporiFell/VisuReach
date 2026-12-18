"""Shadow-only PTS-verified rescaled BGR window seek; actual native evidence remains separate."""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json,re,subprocess,tempfile,time

from adaptive import seal
from bench import MEDIA,PINS
from closure import Grant,wire
from media02 import bind_analysis
from planner import require
from run import stats,delta

def decoded_one(path,size,indices,pts,key_start,shape):
    """Use the EW recipe; parse actual filter input PTS, never infer from the number of outputs."""
    require(0<len(pts)==len(indices)<=96 and size==(320,max(8,round(320*shape[1]/shape[0]))),
            'invalid seek support')
    w,h=size
    pred='+' .join(('eq(pts,%d)'%x if key_start is not None else 'eq(n,%d)'%x)
                   for x in (pts if key_start is not None else indices))
    seek=[] if key_start is None else ['-seek_timestamp','1','-ss',key_start]
    sel=f"select='{pred}',scale={w}:{h},format=bgr24,showinfo"
    with tempfile.TemporaryFile() as log:
        at=stats()
        cmd=['ffmpeg','-v','verbose','-nostats','-xerror','-threads','1','-filter_threads','1',
             '-noautorotate','-copyts',*seek,'-i',str(path),'-map','0:v:0','-vf',sel,
             '-fps_mode','passthrough','-frames:v',str(len(pts)),'-f','rawvideo','-']
        q=subprocess.run(cmd,check=False,stdout=subprocess.PIPE,stderr=log,timeout=120)
        log.seek(0)
        info=log.read().decode(errors='replace')
    measured=tuple(map(int,re.findall(r'Parsed_showinfo[^\n]* n:\s*\d+ pts:\s*(-?\d+) pts_time:',info)))
    tb=re.search(r'config in time_base: (\d+/\d+)',info)
    d=re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',info)
    c=delta(at)
    c.update(parsed=len(measured),emitted=len(q.stdout)//(w*h*3),decoded=int(d[2])if d else None,
             packets=int(d[1])if d else None,return_code=q.returncode)
    complete=(q.returncode==0 and measured==tuple(pts) and tb and int(tb[1].split('/')[0])>0 and
              tb[1]==shape[2] and len(q.stdout)==len(pts)*w*h*3 and d and int(d[3])==0)
    return (sha256(q.stdout).hexdigest() if complete else None),c

def key_hint(media,i):
    # Use one second before the known key picture; exact PTS matching guards
    # the optimization, and an out-of-bounds/empty result does not pick neighbors.
    if media.key[i]<0:return None
    p=media.clock[media.key[i]]['pts']
    t=Fraction(p)*Fraction(media.meta['time_base'])-1
    return str(t.numerator//t.denominator) if t>=0 else None

def main():
    p=ArgumentParser();p.add_argument('media',type=Path);p.add_argument('case',choices=MEDIA)
    p.add_argument('--short',action='store_true');a=p.parse_args()
    stem=MEDIA[a.case];path=(a.media/(stem+'.mp4')).resolve(strict=True)
    g=Grant('s2-seek-proof-'+a.case,PINS[stem],1)
    with bind_analysis(path,g,lambda x:x==g,'D') as (task,m):
        n=len(task.clock);w,h=task.meta['width'],task.meta['height']
        shape=w,h,task.meta['time_base'];outsize=(320,max(8,round(320*h/w)))
        ranges=([(n//2,14)] if a.short else [(60,13),(n//2,14),(n-40,13)])
        expected={};results=[]
        for pair,reverse in enumerate((False,True),1):
            for lo,count in (ranges if not reverse else ranges[::-1]):
                ix=list(range(lo,lo+count));ps=[task.pts[i] for i in ix]
                if key_hint(m,lo) is None:
                    print(wire(dict(case=a.case,pair=pair,window=ix,kind='origin_reference',
                           seek_inapplicable=True)).decode(),flush=True)
                    continue
                for profile in (('walk','seek') if not reverse else ('seek','walk')):
                    hint=key_hint(m,lo) if profile=='seek' else None
                    result,c=decoded_one(path,outsize,ix,ps,hint,shape)
                    invalid=result is None or (profile=='seek' and lo in expected and expected[lo]!=result)
                    if invalid:
                        require(profile=='seek','ordinal reference invalid')
                        # One incompatible pixel is enough to reject exact PTS
                        # seek for that window even if the timestamps matched.
                        reason='pts_or_count_or_decode' if result is None else 'pixel_mismatch'
                        q,f=decoded_one(path,outsize,ix,ps,None,shape)
                        require(q is not None and (lo not in expected or q==expected[lo]),'fallback invalid')
                        result=q;c['fallback']=f;c['reject_reason']=reason
                    c['hint_seconds']=hint
                    task.guard()
                    first=expected.setdefault(lo,result)
                    require(first==result,'scaled BGR seek/reference mismatch')
                    results.append(dict(case=a.case,pair=pair,profile=profile,window=ix,pts=ps,
                                       raster_seal=result,cost=c))
                require(results[-1]['raster_seal']==results[-2]['raster_seal'],'seek/reference mismatch')
                for r in results[-2:]:print(wire(r).decode(),flush=True)
        # Force an invalid future hint, verify rejection and actual sequential fallback
        # at a small fixed address so the negative is bounded on all three sources.
        ix=list(range(61,67));ps=[task.pts[i]for i in ix]
        bad,c=decoded_one(path,outsize,ix,ps,'8',shape)
        require(bad is None,'bad hint was accepted')
        r,f=decoded_one(path,outsize,ix,ps,None,shape)
        require(r is not None,'negative fallback failed')
        print(wire(dict(case=a.case,profile='bad_hint_rejected_then_walk',pts=ps,
                   raster_seal=r,cost=c,walk=f)).decode(),flush=True)

if __name__=='__main__':main()
