"""Offline hash and resource-scope consistency for the supplemental artifact."""
from hashlib import sha256
from pathlib import Path
import json
from medium_readout import read,compute

HERE=Path(__file__).resolve().parent
R=HERE/'results'
PARENT='24a6975c97181ae02b1698920dafe00303cb995d'
def verify():
    medium=read(R/'381-510.jsonl')
    seals=read(R/'381-stage-seals.jsonl')
    prefix=json.loads((R/'381-prefix.json').read_bytes())
    summary=compute(medium,prefix,seals)
    assert summary==json.loads((R/'381-summary.json').read_bytes())
    assert [x['status'] for x in medium]==['stopped','stopped']
    assert [x['cause'] for x in medium]==['wall','wall']
    assert all(x['stage']=='relations' and not x.get('ready_proof') for x in medium)
    assert [x['observer_wall']>0 for x in seals if 'stage' in x]==[True]*4
    assert all(z['status']=='matched stage only' for z in summary['complete_verified_stages'].values())

    separate,shared=read(R/'644-stage.jsonl')
    assert separate['mode']=='separate' and shared['mode']=='shared' and shared['matches_separate']
    for run in (separate,shared):
        assert run['case']=='644' and run['status']=='complete' and run['reason'] is None
        a=run['stage']
        assert a['clock']['source_frame_count']==76185 and a['dacf_edges']==76184
        assert a['proof_count']==a['relationship_roots_run']==0
        assert a['counts']['relation_gray_inputs']==a['counts']['bgr_forwarded_to_dacf']==76185
        assert all(z['decoded']==z['emitted']==76185 for z in a['decoder_legs'])
    X,Y=separate['stage'],shared['stage']
    assert X['clock']==Y['clock'] and X['result_seals']==Y['result_seals']
    assert X['physical_decodes']==X['physical_outputs']==2*Y['physical_decodes']==2*Y['physical_outputs']==152370
    assert Y['counts']['lease_borrowed_frames']==76185 and not Y['explicit_shared_bgr_copy_bytes']
    m=json.loads((HERE/'MEDIUM-LONG-MANIFEST.json').read_bytes())
    assert m['baseline']==PARENT and m['status']=='PARTIAL' and m['qcsf6']=='PARTIAL'
    for f,d in m['files_sha256'].items():
        v=(HERE/f).read_bytes()
        assert sha256(v).hexdigest()==d
        if f.endswith(('.jsonl','.json')):
            assert all(x not in v for x in (b'/tmp/',b'/workspace/',b'data:image/',b'X-Amz-',b'Bearer ',b'file:'))
    print('381 exact stages and prefix; 644 exact bounded stages; manifest verified')
if __name__=='__main__':verify()
