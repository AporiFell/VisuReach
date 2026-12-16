"""Optional independent observer. Read only finalized Q6 EW stage files in a dedicated TMPDIR."""
from pathlib import Path
from hashlib import sha256
from time import sleep, monotonic
import sys, json

def observe(root, source, out, timeout):
    assert not out.exists()
    stop=monotonic()+timeout
    seen=set()
    while monotonic()<stop:
        for receipt in root.glob('*/q6-ew-*/c2/checkpoints/source.json'):
            doc=json.loads(receipt.read_bytes())
            if doc['source']['sha256']!=source:
                continue
            assert doc['source']['source_frame_count']==len(doc['frames'])==doc['source']['sampled_frame_count']
            assert not doc['signature']['disabled'] and doc['signature']['window_seconds']==30
            for candidate in sorted(receipt.parent.glob('window-*.json'),key=lambda p:int(p.stem.split('-')[-1])):
                i=int(candidate.stem.split('-')[-1])
                if i in seen:
                    continue
                raw=candidate.read_bytes()
                w=json.loads(raw)
                assert sorted(w['channels'])==['D1','D2','D3','D4','D5','D6']
                row=dict(source_sha=source, total=len(doc['frames']), window=i, sha256=sha256(raw).hexdigest(),
                         channels=sorted(w['channels']), nominated_indices=len(w['nominated_indices']))
                with out.open('a') as f:
                    print(json.dumps(row,sort_keys=True), file=f)
                seen.add(i)
        if seen and not any(root.glob('*/q6-ew-*/c2/checkpoints/source.json')):
            return
        sleep(2)

if __name__=='__main__':
    observe(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),int(sys.argv[4]))
