"""Audit serial control rows. Only export hashes and counters, never original receipts."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from trials import CONFIG, signature

HERE=Path(__file__).resolve().parent
FIXTURE=json.loads((HERE.parent/'uro-04/relations/hash_check.json').read_bytes())


def lines(p):
    return list(map(json.loads,p.read_bytes().splitlines()))


def write(p,obj):
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def digest(v):
    return sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def redact(seals):
    return seals | {k:digest(seals[k]) for k in ('verification','attestation')}


def export(src,dest):
    dest.mkdir(exist_ok=True)
    ref=json.loads((src/'native.json').read_bytes())
    tagged=json.loads((src/'name.json').read_bytes())
    ref_seal=signature(ref['request'])
    tagged_seal=signature(tagged['request'])
    if tagged_seal['normalized']!=FIXTURE['native_hash_mode']:
        raise ValueError('historical filename gate')
    changed=[k for k,v in ref_seal['checks'].items() if tagged_seal['checks'][k]!=v]
    if set(changed)!={'c2/catalog.json','c5/catalog.json','c6/catalog.json'}:
        raise ValueError('unexpected filename delta')
    write(dest/'reference.json',dict(native=redact(ref_seal),historical_name=redact(tagged_seal),
                                      attribution=ref['profile']['timers'],supervisor=ref['supervisor']))
    with (dest/'control.jsonl').open('w') as f:
        for plan in CONFIG:
            directory=src/('control-'+plan)
            for row in lines(directory/'rows.jsonl'):
                if row['case']!='control' or row['input_sha']!=FIXTURE['source_sha']:
                    raise ValueError('only publish the public control')
                raw=json.loads((directory/(str(row['index'])+'.json')).read_bytes())
                if row['seals']!=ref_seal or signature(raw['request'])!=ref_seal:
                    raise ValueError('complete live seal mismatch')
                row['seals']=redact(row['seals'])
                row['pages']=raw['request']['pages']  # post-close, not the prior progress snapshot
                row['clock_sha']=raw['request']['clock']['raw_sha']
                row['analysis_pipe_payload']=sum(x['emitted'] for x in row['legs'])*320*192*3
                row['io_pressure']=[raw['system_io_pressure_'+s] for s in ['start','end']]
                row['host_iowait']=raw['system_iowait_delta']
                print(json.dumps(row,separators=(',',':'),allow_nan=False),file=f)


def check(dest):
    rows=lines(dest/'control.jsonl')
    ref=json.loads((dest/'reference.json').read_bytes())
    assert ref['historical_name']['normalized']==FIXTURE['native_hash_mode']
    for name,seal in FIXTURE['checked'].items():
        assert ref['native']['native'][name]['sha256']==seal['raw']
    ordered=sorted(rows,key=lambda r:r['start'])
    assert all(a['end']<=b['start'] for a,b in zip(ordered,ordered[1:]))
    assert len({x['clock_sha'] for x in rows})==1
    assert len({digest(x['binding']) for x in rows})==1
    for plan,recipes in CONFIG.items():
        assert [x['recipe'] for x in rows if x['plan']==plan]==recipes
    for row in rows:
        assert row['seals']==ref['native'] and row['status']=='complete' and row['matches']
        assert len(row['seals']['checks'])==16 and len(row['seals']['native'])==3
        assert row['binding']['affinity']==[1,2] and row['sampler']==[0]
        assert row['pages']['closed'] and row['pages']['pairs_done']==row['pages']['pairs_planned']==93
        assert row['counts']['full_frames']==row['counts']['relation_frames']==row['counts']['dacf_frames']==51
        assert row['counts']['dacf_edges']==50 and row['counts']['evolution_records']==52
        assert row['details']['spatial']==328 and row['analysis_pipe_payload']==37601280
        q=row['d1'].get('results')
        if q:
            assert q['ready']==q['bytes']==q['active']==0 and q['joined']==1
            assert q['consumed']==q['submitted']==3 and q['bytes_peak']<=q['limit']
            assert q['active_peak']<=q['slots'] and row['d1']['inflight_rgb_peak']<=row['d1']['rgb_limit']
    a,b=[x['d1']['u7']['prefix'] for x in rows if x['plan']=='diagnosis']
    assert len(a)==93 and a==b
    roots=json.loads((dest/'prefix.json').read_bytes())
    assert all(len(x['seals'])==93 and x['seals']==roots['runs'][0]['seals'] for x in roots['runs'])
    spa=json.loads((dest/'spatial.json').read_bytes())['rows']
    assert len(spa)==6 and len({x['seal'] for x in spa})==1
    assert all(x['pairs']==87 and x['C']==328 and x['study_n']==114 for x in spa)
    checkpoints=lines(dest/'checkpoints.jsonl')
    assert len(checkpoints)==3 and len({digest(x['checks']) for x in checkpoints})==1
    assert [x['channel'] for x in lines(dest/'demand.jsonl')[1:]]==['R0','R1','R3','R4','E']
    header,*scoped=lines(dest/'scoped.jsonl')
    assert header['first_success']==[8,2] and len(scoped)==11
    assert all(x['native_scoped']==x['full_projection']==x['dispatch'] for x in scoped)
    assert all(x['rows']==0 for x in scoped if x['label']=='gap')
    assert any(x['label']=='turn' and x['outside_intermediates']>0 for x in scoped)
    assert any(x['label']=='between' and x['channel']=='R0' and x['rows']==1 for x in scoped)
    assert all(x['selected']['retained']==51 for x in scoped if x['channel']=='E')
    print(len(rows),'serial controls verified, real-media acceptance BLOCKED')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    dest=HERE/'results'
    if len(sys.argv)>1:
        export(Path(sys.argv[1]),dest)
    check(dest)
