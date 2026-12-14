"""Offline review validator. Never runs the plugin, host or candidates."""
import csv
import io
import json
import re
import subprocess
import sys
from lab import HERE, BASE, digest, emit
from meter import audit,N


def run(*args):
    return subprocess.check_output([sys.executable,'-B',*args],cwd=HERE,timeout=100)


def read(name):
    return json.loads((HERE/name).read_bytes())


def receipt(name):
    return read('receipts/'+name+'.json')


s=read('STATUS.json')
assert s['decision']=='READY FOR SECOND REVIEW' and not s['product_authorized']
assert s['joint_signatures']==s['A1']['candidate_runs']==0 and s['A1']['status']=='BLOCKED'
assert s['A0']=='LIMITED PASS' and set(s['approvals'])==set('ABCDE')
assert all(v['identity'] is None and v['approval']=='NOT_FOUND' and v['remaining']
           and v['scope'] and v['refs'] and (HERE/v['document']).exists() for v in s['approvals'].values())
assert s['host_tests']=={'DSH':'NOT_RUN','MCP':'NOT_RUN'}
for path,sha in s['sha256'].items():
    assert digest((HERE/path).read_bytes())==sha,path
assert {str(p.relative_to(HERE)) for p in HERE.rglob('*') if p.is_file() and
        '__pycache__' not in p.parts}==set(s['sha256'])|{'STATUS.json'}
links=0
for doc in HERE.glob('*.md'):
    for target in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
        if target.startswith('https://'):
            assert re.search(r'^https://github.com/AporiFell/[^/]+/(?:blob|tree|commit)/[0-9a-f]{40}(?:/|$)',target),target
        else:
            assert (HERE/target.split('#')[0]).is_file(),target
        links+=1
past=BASE/'closure-2026-12-14'
historic=run(past/'verify_closure.py').decode().splitlines()
groups=dict(A='test_evidence',B='test_time',C='authority',D='resources',E='recovery')
for name in [*groups.values(),'plan']:
    assert run(name+'.py')==(HERE/'receipts'/f'{name}.json').read_bytes(),name
matrix=(HERE/'REGRESSION-MATRIX.md').read_text()
for letter,n in zip(groups,[4,6,4,5,5],strict=True):
    rows=receipt(groups[letter])
    for i in range(1,n+1):
        case=letter+str(i)
        assert '|'+case in matrix and case in s['approvals'][letter]['fixtures']
        if letter=='C':
            assert all(rows[host][case]['real_host']=='NOT_RUN' for host in ['MCP','DSH'])
        else:
            assert case in rows
a=receipt('test_evidence')
for raw,m in zip(a['A1']['raw_rows'],a['A1']['projections'],strict=True):
    assert m['representable'] and digest(raw.encode())==m['row_sha']
    assert m['row_id']==json.loads(raw)['id']
assert len(a['A3']['refusals'])==7 and all(not row['representable'] for row in a['A3']['refusals'])
assert a['A1']['after']==dict(objects=4,visual=1,clusters=1,deliveries=2)
b=receipt('test_time')
assert b['B4']['contract']['observed_ticks'] is None and b['B4']['contract']['observed_span']=='UNKNOWN'
assert b['B5']['selected']['index']==2 and b['B2']['empty_calls']==0
for cases in receipt('authority').values():
    for scenario,record in cases.items():
        events=record['events']
        assert [x['seq'] for x in events]==list(range(len(events)))
        committed=[x for x in events if x['op']=='committed']
        assert [x['sha'] for x in committed]==[digest(bytes.fromhex(x)) for x in record['pipe_hex']]
        assert [x['sha'] for x in committed]==[x['sha'] for x in events if x['op']=='readable']
        for event in committed:
            assert event['policy']==event['current_policy'] and event['subscriber_epoch']==event['current_epoch']
        revoked=next(x['seq'] for x in events if x['op'].startswith('revoke'))
        assert sum(x['seq']<revoked for x in committed)==int(scenario=='C4')
d=receipt('resources')
for key,events in d.items():
    if key=='fixture_only':
        continue
    for x in events:
        assert 0<=x['A']<=x['A']+x['R']<=d['fixture_only']['Q']
        assert x['unknown'] or x['disk']<=x['A']+x['R']
        assert x['A']+x['R']+x['other_host_charge']<=d['fixture_only']['host']
e=receipt('recovery')
for row in e['E1'][2:]:
    assert row['manifest']==row['deliveries']==1 and row['subscriber_slots']==[[1,'b',0,digest(b'calibration-only')]]
    assert row['committed_objects']==[[1,1,1,digest(b'calibration-only'),digest(b'parent')]]
assert e['E3']['contenders']==['exists','published']
crash=[r for r in e['E4'].values() if 'reached' in r]
assert len(crash)==10 and all(r['replay_equal'] for r in crash)
assert sum(r['after']['manifest'] for r in crash)==2
assert e['E5'][0]['held']==1 and e['E5'][-1]['disk']==0
meter=receipt('meter')
assert audit(meter['rows'])==meter['audit'] and meter['audit']['kernel_read_supported']
assert meter['audit']['device_read']=='UNVERIFIED'
expected=digest(bytes(range(256))*(N//256))
for r in meter['rows'].values():
    assert r['child_result']['sha']==expected and r['child_result']['n']==N
initial=receipt('combined/initial')
assert not initial['audit']['kernel_read_supported']
assert initial['audit']['buffered']['child']==[4096,4198400]
fresh=json.loads(run('meter.py'))
assert audit(fresh['rows'])==fresh['audit'] and fresh['audit']['device_read']=='UNVERIFIED'
for r in fresh['rows'].values():
    if 'errno' not in r['child_result']:
        assert r['child_result']['sha']==expected
csv_bytes=run('plan.py','--csv')
assert digest(csv_bytes)==s['A1']['csv_sha256']
tests=list(csv.DictReader(io.StringIO(csv_bytes.decode())))
assert len(tests)==1008 and sum(int(t['limited_primary']) for t in tests)==10
assert not any(t['load']=='cancel_all' and '_p' in t['endpoint'] for t in tests)
old=json.loads((past/'cost.json').read_bytes())['full']
new=receipt('plan')['estimates']['full']
for x,y in zip(['wall_hours','cpu_hours','days_at_80pct','launches'],['hours','cpu_h','days80','starts']):
    assert abs(old[x]-new[y])<1e-8
emit(dict(historical=historic,fixture_groups=groups,isolated_cases=24,host_tests=s['host_tests'],
          file_hashes=len(s['sha256']),links_checked=links,statistical_rows=len(tests),
          csv_sha256=digest(csv_bytes),crash_points=len(crash),meter_rerun=fresh['audit'],
          status=s['decision']))
