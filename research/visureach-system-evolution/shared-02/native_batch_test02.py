"""ABBA, opt-in grouped exact delivery vs single PNGs on actual stock tool chain."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import base64,json,re,time
from bench import MEDIA,PINS
from closure import Grant,wire
from mcp02 import Tools

def arm(path,grant,batch,late,fps):
    start=time.monotonic()
    with Tools(path,grant,lambda g:g==grant,'stock',batch=batch) as t:
        t.start()
        at=time.monotonic()
        i=37*fps if late else 60
        pairs=[t.task.pts[i],t.task.pts[i+12]]
        c=t.call('delivery_request',{'pts':pairs})
        delivery=time.monotonic()-at
        ids=re.findall(r'evidence_id=(\S+)',c[0]['text'])
        seals=[sha256(base64.b64decode(x['data'])).hexdigest()for x in c[1:]]
        at=time.monotonic()
        proof=t.call('claim_verify',{'evidence_ids':ids})
        v=time.monotonic()-at
        p=json.loads(proof[0]['text'])
        native_seals=[x['redecoded_sha256']for x in p['items']]
        assert seals==[t.ids[i][3] for i in ids]
        assert native_seals==[t.ids[i][2] for i in ids]
        native=t.cp.live
    m=native.stats()
    dec=m['decoded']
    assert sum(x['encoded']for x in dec)>=4 and all(x['errors']==0 for x in dec)
    return dict(batch=batch,attachments=seals,seals=native_seals,pts=pairs,verified=len(seals),
                task_wall=time.monotonic()-start,delivery_wall=delivery,proof_wall=v,
                topology=m['starts'],decoders=dec,decoded=sum(x['decoded']for x in dec))

def main():
    p=ArgumentParser();p.add_argument('media',type=Path);p.add_argument('case',choices=MEDIA)
    p.add_argument('--late',action='store_true');a=p.parse_args()
    s=MEDIA[a.case];p=(a.media/(s+'.mp4')).resolve(strict=True)
    g=Grant('shared-02-batch-exact',PINS[s],1)
    fps={'298':30,'381':24,'644':25}[a.case]
    values=[]
    for batch in (False,True,True,False):
        x=arm(p,g,batch,a.late,fps);x.update(case=a.case,late=a.late)
        assert not values or all(x[k]==values[0][k]for k in ('verified','pts','seals','attachments'))
        values.append(x)
        print(wire(x).decode(),flush=True)

if __name__=='__main__':main()
