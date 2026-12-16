"""Actual temporary native MCP host. Separates delivery from independent proof."""
from pathlib import Path
import base64
import hashlib
from io import BytesIO
import json
import os
import re
import statistics
import subprocess
import sys
import time
from PIL import Image

HERE=Path(__file__).resolve().parent
VSE=HERE.parents[1]
sys.path.insert(0,str(VSE/'uro-03'))
from seek import route
from seek.bench import oracle, addresses, digest, need
from checkpoint import trace, Limits
from test_checkpoint import ask, STOP
from live_mcp import source_digest

STAGE=route.stage

def counters():
    return {k:int(v) for k,v in (line.split(':') for line in Path('/proc/self/io').read_text().splitlines())}

def replace(text,a,b):
    need(text.count(a)==1,'research patch drift')
    return text.replace(a,b)

def stage(folder,lazy):
    plug=STAGE(folder,lazy)
    index=plug/'index.js'; inter=plug/'integration.js'
    mode=os.environ['LV_PROOF']
    if mode not in {'stock','forward','grouped'}: raise ValueError('unrecognized proof mode')
    code=index.read_text()
    code=replace(code,'async function decodeFrame(', (HERE/'proof.js').read_text()+'\nasync function decodeFrame(')
    gate=f"proofBatch: (binding, addresses, folder, signal) => proofBatch(binding, {{...config,longProof:'{mode}'}}, addresses, folder, signal),\n    decode:"
    code=replace(code,'    decode: (binding,',f'    {gate} (binding,')
    # Use original defaults for codec threads; count the observed child-thread peak at host level.
    index.write_text(code)
    line='const checkedOriginals = new Map()'
    code=replace(inter.read_text(),line,line+"""
      const groupedProofs = new Map()
      if (backend.proofBatch && PROOF !== 'stock' && ids.length > 1 && ids.length <= 16 && ids.every(id=>evidence.has(id))) {
        const addresses = []
        for (const id of ids) {
          const cite = evidence.get(id);
          const frame = await exact(b,exec,cite.pts)
          addresses.push({frame,cite})
        }
        const batch = await backend.proofBatch(b,addresses,temp,exec.signal)
        for (const [ordinal,p] of batch) groupedProofs.set(ordinal,p)
      }
    """.replace('PROOF',repr(mode)))
    code=replace(code,'const out = join(temp, `${checkedOriginals.size}.png`)\n          await backend.decode(b, frame.source_frame, out, exec.signal)',
                 'const reusedProof = groupedProofs.get(frame.source_frame)\n          const out = reusedProof ?? join(temp, `${checkedOriginals.size}.png`)\n          if (!reusedProof) await backend.decode(b, frame.source_frame, out, exec.signal)')
    inter.write_text(code)
    return plug

def log_count(folder):
    p=folder/'plugin/decode.jsonl'
    return len(p.read_text().splitlines()) if p.exists() else 0

def worker(path,pin,arm,proof,ids,fault):
    route.stage=stage
    os.environ['LV_PROOF']=proof
    before=counters()
    need(source_digest(path)==pin,'wrong media')
    grant=dict(task_id='long-video-evidence',scope='whole:stream0:v1',source=pin)
    with route.LazyCheckpoint(path,grant,allowed_root=path.parent,enable=['grid','navigation'],
           addresses=ids,lazy=arm!='full',share=arm in {'shared','key'},key_hint=arm=='key',fault=fault) as cp:
        plan=cp.run('Exact address source observation only',trace([ask('grid',len(ids),method='predeclared'), STOP]),
                limits=Limits(observations=len(ids)),mode='regression')
        history=plan['view']['history']
        need(plan['reason']==STOP['reason'] and len(history)==1 and not history[0]['error'],'untrustworthy plan')
        result=history[0]['result']
        byid={x['ordinal']:x['pts'] for x in result['candidates']}
        need(set(byid)==set(ids) and len(ids)==len(byid),'missing targets')
        fd=Path(cp.live._folder.name)
        cp.live.direct=True
        cp.live._open(grant)
        cp.live.direct=False
        ts=time.monotonic_ns()
        images,refs,slot_times=[],[],[]
        for i in ids:
            need(cp._valid(grant),'grant expired')
            t=time.monotonic_ns()
            rec,img=cp.live._tool('delivery_request',pts=[byid[i]],reason='Exact original source for independent review')
            m=re.search(r'\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)',rec['text'])
            need(m and (int(m[1]),int(m[2]))==(byid[i],i),'wrong delivered frame')
            need(img['type']=='image' and img['mimeType']=='image/png','no original attachment')
            b=base64.b64decode(img['data'],validate=True)
            with Image.open(BytesIO(b)) as im:
                need(im.size==cp.live.shape,'not native dimensions')
                pixels=hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()
            refs.append(m[3])
            images.append(dict(source_frame=i,pts=byid[i],time_base=cp.live.time_base,rgb=pixels,
                               attachment_sha256=hashlib.sha256(b).hexdigest()))
            slot_times.append(time.monotonic_ns()-t)
        delivery_s=(time.monotonic_ns()-ts)/1e9
        split=log_count(fd)
        ts=time.monotonic_ns()
        p,=cp.live._tool('claim_verify',evidence_ids=refs)
        verify_s=(time.monotonic_ns()-ts)/1e9
        claims=json.loads(p['text'])
        need(claims['video_sha256']==pin and claims['source_integrity']=='verified'
             and claims['semantic_support']=='requires_independent_review'
             and [q['evidence_id'] for q in claims['items']]==refs,'independent integrity or order failure')
        j,=(fd/'cache'/'active-journal-v3').glob('*.jsonl')
        events=[json.loads(l) for l in j.read_text().splitlines() if l.strip()]
        delivered=[f for e in events if e['event']=='delivery_request' and e['video_sha256']==pin for f in e['frames']]
        need(len(delivered)==len(ids),'unbound original')
        for v,x,y in zip(claims['items'],delivered,images,strict=True):
            f=v['frame']
            need(v['evidence_id']==x['evidence_id'] and v['integrity']=='verified'
                 and (x['source_frame'],x['pts'],x['time_base'])==(y['source_frame'],y['pts'],y['time_base'])
                 and (f['source_frame'],f['pts'],f['time_base'])==(y['source_frame'],y['pts'],y['time_base'])
                 and x['png_sha256']==v['original_sha256']==v['redecoded_sha256']
                 and x['attachment_sha256']==y['attachment_sha256'],'reference/hash/PTS mismatch')
            y['png_sha256']=x['png_sha256']
        need(cp._valid(grant) and source_digest(path)==pin,'source/grant changed before output')
        z=fd/'plugin/proof-events'
        diagnostics=[json.loads(l) for l in z.read_text().splitlines()] if z.exists() else []
        idx=[json.loads(q.read_text()) for q in (fd/'cache').rglob('manifest.json') if q.parent.name.startswith(pin)]
        index=[{'samples':len(q['pool']),'source_frames':q['source_frame_count']} for q in idx]
    after=counters()
    log=cp.live.stats()
    need(len(log['decoded'])>=split and all(x['decoded'] is not None for x in log['decoded']),'decoder counter unavailable')
    assert cp.plan.store.closed and not cp.plan.store.payload
    return dict(source=pin,arm=arm,proof=proof,clock=cp.plan.metrics,clock_cache=dict(cp.plan.store.stats),
                index=index,images=images,proof_diagnostics=diagnostics,events=log['starts'],
                delivery=log['decoded'][:split],verification=log['decoded'][split:],
                delivery_wall_s=delivery_s,verification_wall_s=verify_s,open_wall_s=log['initial_open_ns']/1e9,
                slot_ns=slot_times,io={k:after[k]-v for k,v in before.items()},
                output_sha=digest(images),exact_pts_checks=len(ids),independent_passes=len(ids),
                planned=len(ids),originals_delivered=len(images),fault=fault)

if __name__=='__main__':
    x=json.load(sys.stdin); x['path']=Path(x['path']); print(json.dumps(worker(**x)))
