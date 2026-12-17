"""Fixed, inspectable pixel claims. No model, no reuse of analysis raster."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image
from closure import bind, digest
from compare import measure


def proof(path,source,ordinals):
    from chain import LazyCheckpoint,ask,Limits,trace,STOP
    from test_checkpoint import LOOK
    grant=dict(task_id='pixel-check',source=source,scope='whole:stream0:v1')
    refs=[dict(call_id='c1',id=str(i)) for i in ordinals]
    actions=[ask('grid',len(refs),method='predeclared'),dict(LOOK,inspect=refs),STOP]
    with LazyCheckpoint(path,grant,allowed_root=path.parent,enable=['grid','navigation'],
                        addresses=ordinals,lazy=True,share=False) as cp:
        run=cp.run('Compare the same image patch at the requested timestamps.',
                   trace(actions),limits=Limits(context_bytes=4<<20,context_images=len(refs),
                   observations=len(refs)),mode='regression')
        h,=run['view']['history']
        if h['error'] or run['reason']!=STOP['reason'] or len(h['receipts'])!=len(refs):
            raise ValueError('original delivery incomplete')
        seals=[]
        crops={}
        for i,receipt,att in zip(ordinals,h['receipts'],cp.live.attest,strict=True):
            data=cp.live.image(receipt)
            with Image.open(BytesIO(data)) as png:
                image=png.convert('RGB')
                if (image.size!=(320,192) or sha256(image.tobytes()).hexdigest()!=att['rgb']
                        or receipt['sha256_rgb']!=att['rgb'] or receipt['stream']!=0
                        or receipt['ordinal']!=i or receipt['source']!=source
                        or receipt['pts']!=200*i or receipt['time_base']!='1/1000'):
                    raise ValueError('original binding mismatch')
                crops[i]=[image.crop((x,65,x+26,91)).tobytes() for x in (80,112)]
                seals.append(digest([source,i,receipt['pts'],att]))
    checks=['UNKNOWN']*3
    if 8 in crops:
        checks[0]='SUPPORTED' if crops[0][0]==crops[8][1] else 'CONTRADICTED'
        checks[1]='SUPPORTED' if crops[0][0]==crops[8][0] else 'CONTRADICTED'
    # Neither endpoint establishes continuous physical identity or cause.
    return dict(observations=len(seals),seals=seals,verdicts=checks,
                semantic_status=run['status'],decoded_legs=len(cp.live.stats()['decoded']))


if __name__=='__main__':
    bind()
    root=Path(sys.argv[1]).resolve()
    path=root/'control.mkv'
    source=json.loads((Path(__file__).resolve().parent.parent/'uro-04/relations/hash_check.json').read_bytes())['source_sha']
    for lane,ids in [('full',[0,8]),('demand',[0,8]),('under_observed',[0])]:
        data,cost=measure(lambda:proof(path,source,ids))
        print(json.dumps(dict(lane=lane,ordinals=ids,cost=cost,**data)),flush=True)
