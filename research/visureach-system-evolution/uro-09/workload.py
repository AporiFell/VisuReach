"""A fixed synthetic mechanism fixture with six genuine native windows (not natural media)."""
import numpy as np
from pathlib import Path
import subprocess,sys

def fixture(path):
    f=[]
    for w in range(6):
        rng=np.random.default_rng(79+w)
        a,b=rng.integers(30,240,(2,26,26,3),dtype=np.uint8)
        c=rng.integers(12,30,(192,320,3),dtype=np.uint8)
        for i in range(12):
            k=5*min(i,11-i)
            x=c.copy()
            x[65:91,80+k:106+k]=a
            x[74:100,181-k:207-k]=b
            x[0,0,0]=i
            f.append(x.tobytes())
    subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-s','320x192','-pix_fmt','rgb24',
        '-r','5','-i','-','-vf',"setpts='floor(N/12)*160+mod(N,12)'",'-fps_mode','passthrough',
        '-c:v','ffv1','-threads','1','-fflags','+bitexact',path],input=b''.join(f),check=True)
    return path

if __name__=='__main__':fixture(Path(sys.argv[1]))
