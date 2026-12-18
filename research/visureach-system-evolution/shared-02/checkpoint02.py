"""Verify a sealed sanitized Shared-02 research publication; no media or model access."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json

from summarize02 import native,parity,read,record

HERE=Path(__file__).resolve().parent
PINS={'base':'ec798614d1b558e570fc8d537f32de6faefa6025',
 'native_tree':'3ab0ddd45badd4cc913182ca11a0706f5ea39953',
 'ew':'323df669bb806984e18c25b3a75756504d646491',
 'prediloom_optional':'9e212088c930bce2e02d24ef74dbc337ab0a0726'}
CAN_EXT={'.md','.json','.jsonl','.py','.sh'}
DENY_MARKERS=('/tmp/visureach-shared02','/workspace/scratch/',
              'X-Amz-Signature=','data:image/','hf_xxx','"mimeType":"image/png","data"')

def check():
    acc={};proofs=queries=0
    for p in sorted((HERE/'results').glob('*.jsonl')):
        rs=list(read(p))
        assert rs,p
        if not {'events','sampled','lane','status'}<=set(rs[0]):continue
        done=[x for x in rs if x['status']=='complete']
        s=[parity(x)for x in done]
        assert s and all(x==s[0]for x in s),p.name
        for x in done:record(x)
        queries+=sum(len(native(x)[2])for x in done)
        proofs+=sum(native(x)[1][0]['proof']['observations'] for x in done)
        acc[p.stem]=dict(case=rs[0]['case'],arms=[x['lane']for x in rs],
                  completed=len(done),source_has_complete_clock=True,
                  reference_binding=s[0][0],identical_trajectory=True)
    assert acc and proofs>0
    res=HERE/'results'
    mcp=json.loads((res/'mcp-functional298.json').read_text())
    assert mcp['case']=='298' and mcp['analyzed'] and mcp['images']==mcp['verified']==2
    assert mcp['foreign_evidence_rejected'] and mcp['prediloom']=='offline_advisory'
    assert mcp['aks_l']=='bound_without_scorer'
    holdout_stream=json.loads((res/'heldout-stream.json').read_text())
    assert holdout_stream['streams'][0]['index']==0
    selection,recovered=list(read(res/'heldout-source.jsonl'))
    assert selection['kind']=='predeclared-holdout-selection'
    assert recovered['kind']=='archival-length-crc-sha-verified' and recovered['range_payload']<=12<<20
    assert selection['candidate']==recovered['candidate']=='data/026dzf-vc5g.mp4'
    assert recovered['sha256']=='72a386d17777f8adfea283d89b8077346226757e066466a558c76777fa04b68b'
    support={'mcp_original_slots':2,'holdout_exact_archival_bytes':True,'native_batch_abba':False,
             'shadow_scaled_bgr_sources':[]}
    if (res/'batch381-abba.jsonl').is_file():
        grouped=list(read(res/'batch381-abba.jsonl'))
        assert [b['batch']for b in grouped]==[False,True,True,False]
        a=grouped[0]
        assert all(b['verified']==2 and all(b[k]==a[k]for k in ('seals','attachments','pts'))for b in grouped)
        support['native_batch_abba']=True
    for f in sorted(res.glob('seek*.jsonl')):
        sx=list(read(f));assert sx and sx[-1]['profile']=='bad_hint_rejected_then_walk'
        by={}
        for a in sx:
            if 'raster_seal' not in a or 'window' not in a:continue
            assert a['raster_seal']==by.setdefault(tuple(a['pts']),a['raster_seal'])
        assert by
        support['shadow_scaled_bgr_sources'].append(sx[0]['case'])
    raw={}
    for p in sorted(HERE.rglob('*')):
        if not p.is_file() or '__pycache__' in p.parts or p.name=='CHECKPOINT.json':continue
        assert p.suffix in CAN_EXT,p.name
        contents=p.read_bytes()
        if p.suffix in ('.jsonl','.json'):assert all(k.encode()not in contents for k in DENY_MARKERS),p.name
        raw[str(p.relative_to(HERE))]=sha256(contents).hexdigest()
    return dict(pins=PINS,label='SHARED-02 RESEARCH PARTIAL',qcsf6='PARTIAL',
                production_integration=False,paid_api_calls=0,live_agent_experiment=False,
                raw_media_or_PNG_published=False,auxiliary_controls=support,natural_scoped_trajectories=acc,
                actual_independently_verified_original_frames=proofs,
                same_source_ordered_query_outputs_checked=queries,
                environment=dict(python='3.12.16',node='24.24.0',ffmpeg='7.1.6-0+deb13u1',
                       opencv='5.1.0.95',numpy='2.3.5',pillow='13.0.0',psutil='7.2.2'),
                evidence='fixed original PTS and pixel predicates only; unknown causality',
                sha256_by_file=raw)

def main():
    a=ArgumentParser();a.add_argument('--write',action='store_true');r=a.parse_args()
    p=HERE/'CHECKPOINT.json';c=check()
    if r.write:p.write_text(json.dumps(c,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    else:assert json.loads(p.read_text())==c,'research checkpoint drift'
    print('Shared-02 research scope:',len(c['sha256_by_file']),'files,',
          c['same_source_ordered_query_outputs_checked'],'query outputs,',
          c['actual_independently_verified_original_frames'],'original verification slots; QCSF-6 remains PARTIAL.')
if __name__=='__main__':main()
