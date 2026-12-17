"""Synthetic controls only; no natural, model, acquisition or QA claims."""
import argparse,json
from pathlib import Path
import subprocess

def render(path, mode):
    if mode=="u4":
        from bursts import render as baseline
        baseline(path,180)
        return
    import numpy as np
    n=46
    rng=np.random.default_rng(20261217)
    canvas=rng.integers(12,45,(192,320,3),dtype=np.uint8)
    a,b,c=rng.integers(30,240,(3,26,26,3),dtype=np.uint8)
    chunks=[]
    for i in range(n):
        img=canvas.copy()
        # Reversal, two competing moving pieces, one lookalike decoy.
        d=2*(i if i<23 else 46-i)
        img[65:91,80+d:106+d]=a
        img[74:100,190-d:216-d]=b
        img[100:126,260-d//2:286-d//2]=c if i<21 else a
        img[0,0,0]=i
        chunks.append(img.tobytes())
    t="N*100" if mode=="cfr" else "28750+floor(N/3)*281+mod(N,3)*67"
    subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","rgb24",
                    "-s","320x192","-r","10","-i","-","-vf","settb=1/1000,setpts='"+t+"'",
                    "-fps_mode","passthrough","-enc_time_base","1/1000","-c:v","ffv1",
                    "-threads","1","-fflags","+bitexact",str(path)],input=b"".join(chunks),check=True)
    print(json.dumps(dict(control=mode,frames=n)))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["u4","cfr","vfr"])
    p.add_argument("output",type=Path)
    a=p.parse_args()
    if a.output.exists(): p.error("select a new path")
    render(a.output,a.mode)
