"""Capture finalized whole-run relation counters while an isolated attempt remains active."""
from pathlib import Path
from hashlib import sha256
from time import sleep, monotonic
import json,sys

if __name__=='__main__':
    root,digest,out,seconds,*opts=sys.argv[1:]
    assert opts in ([],['--index'])
    filename='gap.json' if opts else 'relations-receipt.json'

    deadline=monotonic()+int(seconds)
    while True:
        for p in Path(root).glob('*/q6-ew-*/c2/'+filename):
            if opts:
                if json.loads((p.parent/'checkpoints'/'source.json').read_bytes())['source']['sha256']!=digest:
                    continue
                counts={}
                for name in ('receipt.json','scan.json','gap.json'):
                    buf=(p.parent/name).read_bytes()
                    doc=json.loads(buf)
                    counts[name]=dict(bytes=len(buf),sha=sha256(buf).hexdigest())
                    for field in ('measurements','edges','frames'):
                        if field in doc:
                            counts[name][field]=len(doc[field])
                with open(out,'x') as f:
                    print(json.dumps(counts,sort_keys=True),file=f)
                sys.exit(0)
            body=p.read_bytes()
            receipt=json.loads(body)
            if receipt['source_sha256']!=digest:
                continue
            sizes={k:(p.parent/k).stat().st_size for k in ('measurements.json.gz','routes.json')}
            with open(out,'x') as f:
                print(json.dumps(dict(sha256=sha256(body).hexdigest(),receipt=receipt,sizes=sizes),sort_keys=True),file=f)
            sys.exit(0)
        if monotonic()>=deadline:
            sys.exit('No complete receipt observed')
        sleep(2)
