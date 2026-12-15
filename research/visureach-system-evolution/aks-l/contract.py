"""Small executable constraints for a draft AKS-L result envelope. Not an RPC."""
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

from bench import HYPOTHESES, ROLES, js, sha


def validate(e, obs):
    # Hard allow-list, no raw pixels, executable paths or delivery authority.
    assert set(e)=={'version','state','query_digest','source','clock','scope','budget','parameters',
                    'coverage','candidates','rivals','remaining','proposal_only','next'}
    assert e['version']=='aks-l/draft0' and e['proposal_only'] is True
    assert e['state'] in ('incomplete','covered','unavailable','unknown')
    assert e['query_digest']==sha(js(obs['query']).encode())
    assert e['source']==obs['source_sha256'] and e['clock']==obs['time_base']
    assert e['budget']==obs['query']['budget'] and e['scope']=='one_bound_task'
    assert e['remaining'] and set(e['remaining'])<=set(HYPOTHESES)
    assert set(e['rivals'])==set(HYPOTHESES)
    for h,v in e['rivals'].items():
        assert v in ('open','conflicted','inconsistent_under_model')
        assert (h in e['remaining'])==(v!='inconsistent_under_model')
    par=e['parameters']
    assert set(par)=={'scales','component_order','calibration','tie_break','reuse'}
    assert par['component_order']==['appearance','timing','relation','conflict']
    assert par['scales']==[1,2,4] and par['calibration']=='none'
    assert par['reuse']=='task_local_only' and par['tie_break']=='pts_then_xy_then_slot'
    assert set(e['coverage'])==set(ROLES)
    assert all(v in ('pending','measured','occluded','unavailable') for v in e['coverage'].values())
    if e['coverage']['route']!='measured':
        assert set(e['remaining'])==set(HYPOTHESES)
    if e['state']=='covered':
        assert all(v=='measured' for v in e['coverage'].values())
    assert e['next'] in ('request_observation','refine','defer')
    budget=e['budget']
    assert len(e['candidates'])<=budget['boxes']
    assert len({c['pts'] for c in e['candidates']})<=budget['roots']
    for c in e['candidates']:
        assert set(c)=={'slot','pts','native_xywh','scale','components','parents','hypotheses','disposition'}
        assert c['slot'] in ROLES and c['pts'] in obs['pts'] and c['scale'] in par['scales']
        x,y,w,h=c['native_xywh']
        assert all(type(a) is int for a in (x,y,w,h))
        assert 0<=x<x+w<=obs['shape'][2] and 0<=y<y+h<=obs['shape'][1] and w*h<=budget['area_each']
        assert len(c['components'])==len(par['component_order'])
        assert all(a is None or (type(a) in (int,float) and math.isfinite(a) and 0<=a<=1)
                   for a in c['components'])
        assert c['hypotheses'] and set(c['hypotheses'])<=set(HYPOTHESES)
        assert c['disposition'] in ('explore','measure','revisit')
        if any(a is not None for a in c['components']):
            assert c['parents']
        assert len(set(c['parents']))==len(c['parents']) and all(
            isinstance(s,str) and s.startswith('measurement:') and len(s)<=96 for s in c['parents'])
    # A type check is NOT a live ledger lookup, an access check, or an observation.
    return True


def example(obs):
    return dict(version='aks-l/draft0',state='incomplete',proposal_only=True,
                query_digest=sha(js(obs['query']).encode()),source=obs['source_sha256'],
                clock=obs['time_base'],scope='one_bound_task',budget=obs['query']['budget'],
                parameters=dict(scales=[1,2,4],component_order=['appearance','timing','relation','conflict'],
                                calibration='none',tie_break='pts_then_xy_then_slot',reuse='task_local_only'),
                coverage={r:'pending' for r in ROLES},rivals={h:'open' for h in HYPOTHESES},
                remaining=list(HYPOTHESES),next='request_observation',candidates=[
                    dict(slot='route',pts=obs['pts'][0],native_xywh=[0,0,12,12],scale=1,
                         components=[None]*4,parents=[],hypotheses=list(HYPOTHESES),disposition='explore')])


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    records=[]
    for path in sorted((Path(sys.argv[1])/'input').glob('*.json')):
        obs=json.loads(path.read_text())
        e=example(obs)
        assert validate(e,obs)
        for patch in [dict(proposal_only=False),dict(claim='verified'),dict(source='different'),
                      dict(remaining=['port_0']),dict(state='covered'),dict(clock=[1,7]),
                      dict(candidates=e['candidates']*7),
                      dict(candidates=[dict(e['candidates'][0],components=[1,0,1,0])])]:
            trial=deepcopy(e)
            trial.update(patch)
            try:
                validate(trial,obs)
            except AssertionError:
                continue
            raise AssertionError('bad test envelope accepted')
        records.append(e)
    assert len(records)==112
    out=Path(__file__).with_name('example.json')
    if '--freeze' in sys.argv:
        with out.open('x') as f:
            f.write(json.dumps(records[0],indent=2)+'\n')
    else:
        assert json.loads(out.read_text())==records[0]
    print('112 empty-state envelopes, 896 rejection controls; no observations or locator')
