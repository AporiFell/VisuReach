"""Optional operator-only independent proof grouping after a Q6 analysis request.

The parent Long-Video native proof backend is reused, not copied. Caller must
hold the same active grant and pass exact pre-declared addresses. No model
tool, cached delivery proof, or release integration is provided.
"""
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json,os,re,sys
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from PIL import Image
HERE=Path(__file__).resolve().parent
VSE=HERE.parents[1]
sys.path.insert(0,str(VSE/'long-video'/'precise'))
from inspect_live import route, stage
from checkpoint import require, source_digest

@contextmanager
def native_batch(mode):
    require(mode in {'stock','forward','grouped'},'unknown proof recipe')
    # Temporary process-level hook. Use an isolated serial operator worker.
    with patch.object(route,'stage',stage),patch.dict(os.environ,{'LV_PROOF':mode}):
        yield

def observe_group(cp,planned,*,original_slots,context_bytes,context_images):
    """Retrieve the exact native addresses, then issue one native claim_verify."""
    require(cp.active and cp.used and cp.observer and cp.plan and cp.live and not cp.parallel_safe
            and not getattr(cp,'uro04_observation_used',False),'not fresh serial verified operator request')
    require(type(original_slots) is int and 1<=original_slots<=16
            and type(context_images) is int and 0<context_images<=original_slots
            and type(context_bytes) is int and 0<context_bytes<=32<<20,'invalid resource reservation')
    grant=dict(cp.grant)
    require(cp._valid(grant) and source_digest(cp.path)==grant['source'],'revoked')
    candidates=planned['candidates']
    require(planned['planned_only'] and planned['stream']==0 and type(candidates) is list
            and 0<len(candidates)<=context_images and len(candidates)<=original_slots
            and planned['time_base'] and cp.plan.snapshot
            and candidates==json.loads(cp.plan.snapshot)['candidates'],'mismatched plan')
    require(type(planned['time_base']) is str and planned['time_base']==json.loads(cp.plan.snapshot)['time_base'],
            'mismatched planned time base')
    cp.uro04_observation_used=True
    live=cp.live
    with live._lock:
        live.direct=True
        try: live._open(grant)
        finally: live.direct=False
        require(live.time_base==planned['time_base'],'unbound native time base')
        folder=Path(live._folder.name)
        pngs,refs,images=[],[],[]
        used=0
        begin=perf_counter()
        for row in candidates:
            i,p=row['ordinal'],row['pts']
            require(cp._valid(grant) and type(i) is type(p) is int,'revoked or incomplete exact address')
            receipt,png=live._tool('delivery_request',pts=[p],reason='Inspect predeclared original source')
            match=re.search(r'\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)',receipt['text'])
            require(match and (int(match[1]),int(match[2]))==(p,i)
                    and png['type']=='image' and png['mimeType']=='image/png','invalid original address or attachment')
            pic=b64decode(png['data'],validate=True)
            used+=len(pic)
            require(used<=context_bytes and cp._valid(grant),'context exhausted or revoked')
            with Image.open(BytesIO(pic)) as image:
                require(image.size==live.shape,'wrong pixels')
                pixels=sha256(image.convert('RGB').tobytes()).hexdigest()
            refs.append(match[3]);pngs.append(pic)
            images.append(dict(source_frame=i,pts=p,time_base=live.time_base,rgb=pixels,attachment_sha256=sha256(pic).hexdigest()))
        elapsed=perf_counter()-begin
        logs=folder/'plugin/decode.jsonl'
        split=len(logs.read_text().splitlines())
        t=perf_counter()
        require(cp._valid(grant),'revoked before proof')
        block,=live._tool('claim_verify',evidence_ids=refs)
        verified_wall_s=perf_counter()-t
        proof=json.loads(block['text'])
        require(proof['video_sha256']==grant['source'] and proof['source_integrity']=='verified'
                and proof['semantic_support']=='requires_independent_review'
                and refs==[x['evidence_id'] for x in proof['items']],'unverified batch')
        j,=(folder/'cache'/'active-journal-v3').glob('*.jsonl')
        journal=[json.loads(l) for l in j.read_text().splitlines() if l.strip()]
        hit={f['evidence_id']:f for e in journal if e['event']=='delivery_request'
             and e['video_sha256']==grant['source'] for f in e['frames']}
        for item,pic in zip(proof['items'],images,strict=True):
            frame=item['frame']; e=hit[item['evidence_id']]
            require(item['integrity']=='verified'
                    and (frame['source_frame'],frame['pts'],frame['time_base'])==
                        (e['source_frame'],e['pts'],e['time_base'])==
                        (pic['source_frame'],pic['pts'],pic['time_base'])
                    and item['original_sha256']==item['redecoded_sha256']==e['png_sha256']
                    and pic['attachment_sha256']==e['attachment_sha256'],'independent native receipt mismatch')
            pic['native_sha256']=e['png_sha256']
        require(cp._valid(grant) and source_digest(cp.path)==grant['source'],'source or grant changed')
        all_l=[json.loads(l) for l in logs.read_text().splitlines()]
        for ref,png in zip(refs,pngs,strict=True): live._images[ref]=png
        diagnostics=folder/'plugin/proof-events'
        return dict(source=grant['source'],images=images,delivered_context_bytes=used,
                    proof_count=len(proof['items']),semantic_status='UNKNOWN',delivery_s=elapsed,
                    proof_s=verified_wall_s,delivery=all_l[:split],independent=all_l[split:],
                    events=[json.loads(l) for l in diagnostics.read_text().splitlines()] if diagnostics.exists() else [])
