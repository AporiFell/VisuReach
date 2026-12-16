"""Budgeted full-source trials. Stops are not endpoints or timing samples."""
from chain import run,save,prepare,Path
import sys
media,out,*names=sys.argv[1:]
for name in names:
    packet=prepare((Path(media)/(name+'.mp4')).resolve())
    for i,mode in enumerate(['separate','lease','lease','separate']):
        r=run(dict(mode=mode,**packet),90)
        save(out,dict(order=i,input_sha=packet['digest'],expected_frames=packet['n'],**r))
        if r['status']!='complete':break
