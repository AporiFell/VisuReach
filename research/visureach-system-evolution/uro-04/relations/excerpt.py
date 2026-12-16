"""Extra A arm only: all frames of a short contiguous natural-input control, never C."""
from pathlib import Path
from hashlib import file_digest
import json, subprocess, tempfile, sys
from request import HERE, prepare, save
from monitor import run

def excerpt(src, dst):
    with src.open('rb') as f:
        digest = file_digest(f,'sha256').hexdigest()
    hashes = HERE.parents[1]/'uro-03/academic/videomme_media_hashes.json'
    assert src.stem == 'GWNzRtKzIRA' and digest == json.loads(hashes.read_bytes())['sha256'][src.stem]
    # 72 consecutive decoded images from the beginning, no temporal subsampling.
    # Derivative research input has its own source hash and Matroska time base.
    args = ['ffmpeg','-v','error','-noautorotate','-i',src,'-map','0:v:0',
            '-frames:v','72','-fps_mode','passthrough','-c:v','ffv1',
            '-threads','1','-fflags','+bitexact',dst]
    subprocess.run(args,check=True)
    packet = prepare(dst)
    assert packet['n']==72
    return packet, digest

if __name__ == '__main__':
    src, out = sys.argv[1:]
    with tempfile.TemporaryDirectory() as d:
        packet, parent = excerpt(Path(src).resolve(),Path(d)/'natural-control.mkv')
        reference = None
        for i, mode in enumerate(['resident','window','window','resident']):
            r = run(dict(mode=mode,**packet),120)
            save(out,dict(order=i,source_parent_sha=parent,input_sha=packet['digest'],
                          expected_frames=packet['n'],**r))
            assert r['status']=='complete'
            if reference is None:
                reference = r['normalized']
            assert reference == r['normalized']
