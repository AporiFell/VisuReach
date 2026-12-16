"""One extended-budget trial, not part of an ABBA contrast."""
from chain import run,save,prepare,Path
import sys
src,out,mode,cap=sys.argv[1:]
packet=prepare(Path(src).resolve())
r=run(dict(mode=mode,**packet),int(cap))
save(out,dict(input_sha=packet['digest'],expected_frames=packet['n'],**r))
