"""Re-evaluate saved, sanitized rows without any original evidence."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
D=HERE/'results'


def read(name):
    return json.loads((D/name).read_bytes())


def check():
    ref=json.loads((HERE.parent/'uro-07/results/reference.json').read_bytes())['native']
    from series8 import PLANS, CONTROL, NAMES, SEAL
    for case,key in NAMES.items():
        gate=read(case+'.json')
        assert gate['status']=='BLOCKED' and gate['reason']=='missing' and gate['sha256']==SEAL[key]
    rows=[]
    for group,n in [('packet',4),('windows-initial',3),('windows',4),('bundle',4),('baseline',4),('diagnosis',2)]:
        block=list(map(json.loads,(D/(group+'.jsonl')).read_bytes().splitlines()))
        assert len(block)==n
        assert [x['recipe'] for x in block]==PLANS[group.split('-')[0]][:n]
        for i,x in enumerate(block):
            assert x['index']==i and x['case']=='control' and x['worker']=='1,2'
            if group=='windows-initial' and i==2:
                assert x['status']=='failed' and 'seals' not in x
                continue
            assert x['matches'] and x['status']=='complete' and x['seals']==ref
            assert x['input_sha']==CONTROL['source_sha'] and x['proof_pts']==33800
            assert x['proof_decodes'] and x['counts']['dacf_edges']==50
            assert x['counts']['relation_frames']==x['counts']['dacf_frames']==x['counts']['full_frames']==51
            assert len(x['seals']['checks'])==16 and len(x['seals']['native'])==3
            assert bool(x['d1'].get('compact'))==('compact' in x['recipe'])
            assert x['binding']['affinity']==[1,2] and x['sampler']==[0]
            assert x['pages']['pairs_planned']==x['pages']['pairs_done']==93
            assert x['pages']['closed'] and x['counts']['evolution_records']==52
            assert x['details']['spatial']==328 and x['frames']==51
            m=x['d1']
            if 'results' in m:
                q=m['results']
                assert q['active']==q['ready']==q['bytes']==0 and q['joined']==1
                assert q['submitted']==q['consumed']==3 and q['bytes_peak']<=q['limit']
                assert q['active_peak']<=q['slots'] and m['inflight_rgb_peak']<=m['rgb_limit']
        rows.extend(block)
    assert all(a['end']<=b['start'] for a,b in zip(rows,rows[1:]))
    assert len({x['clock_sha'] for x in rows if x['status']=='complete'})==1
    a,b=[x['d1']['u7'] for x in rows if x['plan']=='diagnosis']
    assert a['prefix']==b['prefix'] and len(a['prefix'])==93 and b['reuse_lk_calls']==96
    assert a['write_C_n']==b['write_C_n']==328
    spatial=read('spatial.json')['result']['rows']
    assert len(spatial)==6 and len({x['seal'] for x in spatial})==1
    assert all((x['C'],x['pairs'],x['study_n'])==(328,87,114) for x in spatial)
    d1=read('d1.json')['result']
    assert len(d1)==4 and all(x['checks']==d1[0]['checks'] and x['checkpoint_count']==51 for x in d1)
    assert all(x['queue']['joined']==1 and not x['queue']['bytes'] for x in read('faults.json')['result'])
    roots=read('prefix.json')['runs']
    assert len(roots)==4 and all(len(x['seals'])==93 and x['seals']==roots[0]['seals'] for x in roots)
    print('20 complete controls, 1 preserved failure, ordered stage checks passed')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    check()
