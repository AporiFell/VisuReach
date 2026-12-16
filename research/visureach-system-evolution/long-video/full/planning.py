"""Clock-derived native comparison plans, not completed measurements."""
from study import U,wire,sys,os,Path,sha256,json
sys.path.insert(0,os.environ['Q5_EW'])
from evidenweft_runtime.clock import probe_source,comparison_plan

def evaluate(path):
    stream,clock=probe_source(path)
    assert json.loads((U/'academic/videomme_media_hashes.json').read_bytes())['sha256'][path.stem]==stream['sha256']
    native=comparison_plan(clock,'scale')
    union=set().union(*native.values())
    windows=len(set(int(c['seconds']//30) for c in clock))
    n=len(clock)
    assert len(native['adjacent'])==n-windows
    h=max(8,round(320*stream['height']/stream['width']))
    return dict(video=path.stem,stream=stream,clock_sha256=sha256(wire(clock)).hexdigest(),
            native_planned_pairs={k:len(v) for k,v in native.items()},distinct_planned_pairs=len(union),
            windows=windows,dacf_adjacent=n-1,plane_size=[320,h],bgr_bytes=3*320*h*n,
            gray_bytes=320*h*n,together_gib=4*320*h*n/2**30)
if __name__=='__main__':
    media,out,*names=sys.argv[1:]
    with open(out,'wb') as target:
        for name in names:
            target.write(wire(evaluate(Path(media)/(name+'.mp4')))+b'\n');target.flush()
