"""A matching PTS with wrong pixels, or wrong PTS, must use independent fallback."""
from pathlib import Path
import hashlib
import json
import subprocess
import tempfile

import inspect_live as core
from seek.bench import oracle

CASES=('none','address','bytes')

def check(path,pin,fault):
    previous=core.STAGE
    def staged(folder,lazy):
        return previous(folder,lazy)
    original_replace=core.replace
    def transform(text,old,new):
        # Modify only the proof prototype, never delivery or stock verification.
        if old=='async function decodeFrame(' and fault=='address':
            new=original_replace(new,"seek ? r.pts : r.index","seek ? r.pts : r.index+1")
        if old=='async function decodeFrame(' and fault=='bytes':
            new=original_replace(new,'showinfo=checksum=0,format=rgb24','showinfo=checksum=0,negate,format=rgb24')
        return original_replace(text,old,new)
    core.STAGE=staged
    core.replace=transform
    try:
        r=core.worker(path,pin,'shared','forward',[3,13,21],None)
    finally:
        core.STAGE=previous
        core.replace=original_replace
    assert r['independent_passes']==3 and len(r['delivery'])==3
    assert len(r['verification'])==({'none':1,'bytes':4,'address':4}[fault])
    return r|{'control':fault}

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'control.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                'testsrc2=s=96x64:r=10:d=3','-c:v','libx264','-threads','1',
                '-pix_fmt','yuv420p','-video_track_timescale','1000','-fflags','+bitexact',p],check=True)
        with p.open('rb') as h: pin=hashlib.file_digest(h,'sha256').hexdigest()
        rows=[check(p,pin,f) for f in CASES]
        assert len({r['output_sha'] for r in rows})==1
        oracle(p,[3,13,21],rows)
        print(json.dumps({'external_oracle':True,'synthetic_mechanism_control':True,'rows':rows},indent=2))
