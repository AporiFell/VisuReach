"""Generated PTS-span stress only. 3 distinct 17-frame bursts at 5fps, never a dense-video surrogate."""
from chain import prepare,run,save,Path,tempfile,subprocess,sys

def render(src,duration):
    import numpy as np
    clips=[]
    for seed in (10,18,24):
        rng=np.random.default_rng(seed)
        a,b=rng.integers(30,240,(2,26,26,3),dtype=np.uint8)
        canvas=rng.integers(12,30,(192,320,3),dtype=np.uint8)
        for i in range(17):
            shift=4*min(i,16-i)
            frame=canvas.copy()
            frame[65:91,80+shift:106+shift]=a
            frame[74:100,181-shift:207-shift]=b
            frame[0,0,0]=i
            clips.append(frame.tobytes())
    expr=f"setpts='if(lt(N,17),N,if(lt(N,34),N-17+160,N-34+{duration*5-17}))'"
    subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-s','320x192','-pix_fmt','rgb24',
          '-r','5','-i','-','-vf',expr,'-fps_mode','passthrough','-c:v','ffv1','-threads','1','-fflags','+bitexact',src],
          input=b''.join(clips),check=True)
    packet=prepare(src)
    assert packet['n']==51 and packet['pts']==33800 and packet['base']=='1/1000'
    return packet

if __name__=='__main__':
    out,*names=sys.argv[1:]
    for name in names:
        with tempfile.TemporaryDirectory() as folder:
            packet=render(Path(folder)/('bursts'+name+'.mkv'),int(name))
            common=None
            for i,m in enumerate(['separate','lease','lease','separate']):
                r=run(dict(mode=m,**packet),90)
                save(out,dict(order=i,**r))
                if r['status']!='complete':break
                if not common:common=r['normalized']
                assert common==r['normalized'],r['checks']
                assert r['measurement']['evolution_records']>0
