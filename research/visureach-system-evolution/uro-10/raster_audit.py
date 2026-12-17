"""CPU-only, untimed equality tests. Never grants a live cross-recipe lease."""
import json, os, re, subprocess as sp,sys,tempfile
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from trials10 import media, HERE
from run10 import bind, immutable_owner
import numpy as np

def audit(src,expected):
    capability=bind()
    from evidenweft_runtime.clock import probe_source,raster_stream
    from v05.engine import select_expression, CFG
    from evidenweft_runtime.demand import support_windows
    import cv2
    info,clock=probe_source(src)
    assert info['sha256']==expected
    n=len(clock)
    width=CFG['width']; height=max(8,round(info['height']*width/info['width']))
    assert width==320
    ordinals=list(range(n)); count=Counter()
    d1_hashes=[]; ref=[]
    def digest(a):return sha256(a.tobytes()).digest()
    with tempfile.TemporaryDirectory() as folder:
        flt=Path(folder)/'native.ffilter'
        flt.write_text(f"select='{select_expression(ordinals)}',scale={width}:{height},format=rgb24",encoding='ascii')
        log=Path(folder)/'native.log'
        with sp.Popen(['ffmpeg','-v','error','-xerror','-noautorotate','-i',str(src),'-map','0:v:0',
                     '-/filter:v',str(flt),'-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],
                     env=dict(os.environ,FFREPORT=f'file={log}:level=40'),stdout=sp.PIPE) as q:
            for row in clock:
                b=q.stdout.read(width*height*3)
                assert len(b)==width*height*3 and row['frame']==len(d1_hashes)
                d1_hashes.append(sha256(b).digest())
            assert not q.stdout.read(1) and q.wait()==0
        def curves(s):
            m=re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',s)
            f=re.search(r'Output stream #0:0 \(video\): (\d+) frames encoded',s)
            assert m and f and int(m[3])==0
            return dict(packets=int(m[1]),decoded=int(m[2]),emitted=int(f[1]))
        io={'d1_native_rgb':curves(log.read_text())}
        assert io['d1_native_rgb']['emitted']==n
        original=sp.Popen.__init__
        passes=[]
        def observe(self,args,*a,**kw):
            if isinstance(args,(tuple,list)) and Path(args[0]).name=='ffmpeg':
                log=Path(folder)/f'pass-{len(passes)}.log'
                passes.append(log)
                kw['env']=dict(kw.get('env') or os.environ,FFREPORT=f'file={log}:level=40')
            return original(self,args,*a,**kw)
        with patch.object(sp.Popen,'__init__',observe):
            for i,a in enumerate(raster_stream(src,(width,height),n)):
                count['immutable_bgr_backings']+=immutable_owner(a,np) is not None
                ref.append(digest(cv2.cvtColor(a,cv2.COLOR_BGR2RGB)))
                count['d1_rgb_equals_bgr_swap']+=ref[-1]==d1_hashes[i]
            assert len(ref)==n
            io['ew_all_bgr']=curves(passes[-1].read_text())
            # Actual source trusted ROI trajectory, not a fixed equal-time sample.
            from chain import prepare
            bounds=prepare(src)['bounds']
            for j,bb in enumerate(bounds):
                ws=support_windows(clock,bb)
                ids=[i for i,r in enumerate(clock) if int(r['seconds']//30) in ws]
                p0=len(passes)
                for k,im in zip(ids,raster_stream(src,(width,height),len(ids),pix_fmt='rgb24',ordinals=ids),strict=True):
                    b=digest(im)
                    count['ew_roi_checked']+=1
                    count['ew_roi_equals_native_d1']+=b==d1_hashes[k]
                    count['ew_roi_equals_bgr_swap']+=b==ref[k]
                io[f'ew_roi_{j}']=[curves(data.read_text()) for data in passes[p0:]]
        return dict(source_sha=expected,frames=n,pts_time_base=info['time_base'],plane=[width,height],
                    checks=dict(count),decoder=io,ew=capability['ew'],
                    status='byte equality observations only; cross-recipe admission remains disabled')

if __name__=='__main__':
    root,case=sys.argv[1:]
    if case!='298':raise ValueError('only approved short-source diagnostic')
    path,h=media(Path(root),case)
    print(json.dumps(audit(path,h),allow_nan=False,indent=2))
