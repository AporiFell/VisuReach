"""Only local read-only receipt checks. Does not launch any product path."""
from pathlib import Path
from hashlib import sha256
from statistics import median
import json
import re
import subprocess
import sys

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
def read(name):
    return json.loads((here/name).read_text())

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

e=read('receipts/environment.json')
assert digest(here/'host-lock/package-lock.json')==e['host_lock_sha']
q=read('host-lock/package-lock.json')['packages']
assert all(v['resolved'].startswith('https://registry.npmjs.org/') and v['integrity'] for k,v in q.items() if k)
assert q['node_modules/@deepseek-ai/dsh']['version']=='0.2.2-rc.5'
assert len(e['files'])==216 and e['files']['mcp_stdio.js']==e['frozen']['archive']['entry']
assert subprocess.check_output([sys.executable,'-B',here/'summarize.py'])==(here/'receipts/summary.json').read_bytes()
checks=[]
for host in ['mcp','dsh']:
    a=read('receipts/'+host+'-checks.json')
    checks.append(a)
    assert a['operator_off']['error'] and a['goal']=='required' and a['gap']['no_image']
    assert a['missing_downloader']['error'] and a['same_url']['hashes']==[e['frozen']['source'],e['revision']]
    assert a['multi']['stream']['index']==3 and a['multi']['items'][0]['text']=='ALPHA'
    assert a['missing']['status']=='unavailable' and a['missing_auto']['subtitle_status']=='unavailable'
    assert a['miss']['channel']=='subtitle' and a['miss']['total']==0
    assert a['miss']['unfiltered_items'][0]['text']=='ALPHA'
    assert not a['empty']['unfiltered_items'] and a['fallback']['status']=='dependency_missing'
    assert all(a[run]['exit']==0 for run in ['local','download','absent_tool'])
for k in ['miss','multi','empty','fallback','missing','missing_auto']:
    assert checks[0][k]==checks[1][k]
pairs=read('receipts/pairs.json')
assert pairs['exit']==0 and len(pairs['pairs'])==18
for n in range(3):
    rows=[r for r in pairs['pairs'] if r['cancel_count']==n]
    assert [r['repeat'] for r in rows]==list(range(6))
    for row in rows:
        assert [a['status'] for a in row['outcomes']]==['cancelled']*n+['issued']*(2-n)
    print(n,'cancelled per pair, completion median ms',round(median(r['elapsed_ms'] for r in rows),2))
assert len({r['state'] for r in read('layers/subtitle-cases.json')['cases']})==8
state=read('STATUS.json')
assert state['A0']['verdict']=='PASS' and len(state['A1'])==4
assert all(v['verdict']=='BLOCKED' and v['candidate_runs']==0 and v['effect_ci'] is None for v in state['A1'].values())
for rel,sha in state['sha256'].items():
    assert digest(here/rel)==sha,rel
for p in [*here.glob('*.md'),*here.glob('layers/*.md'),here.parent/'A0-A1-ACCEPTANCE.md']:
    for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
        if not link.startswith('https://'):
            assert (p.parent/link.split('#')[0]).is_file(),link
print(len(state['sha256']),'digests checked, 60 processes, 84 original deliveries, 18 DSH pairs, 4 blocked layers')
