"""Verify locally available archive, independent audit, cost model and calibration."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

if not __debug__:
    raise RuntimeError("assertions required")
here=Path(__file__).resolve().parent
def run(name):
    return subprocess.check_output([sys.executable,'-B',name],cwd=here)
def read(name):
    return json.loads((here/name).read_bytes())
status=read('STATUS.json')
old=read('../STATUS.json')
assert old['addenda'][-1]['file']==here.name+'/STATUS.json'
assert old['addenda'][-1]['sha256']==hashlib.sha256((here/'STATUS.json').read_bytes()).hexdigest()
for path,digest in status['sha256'].items():
    assert hashlib.sha256((here/path).read_bytes()).hexdigest()==digest,path
assert status['decision']=='READY FOR FSE REVIEW'
assert set(status['coordination'])==set("ABCDE")
assert all(x['approval']=='NOT FOUND' and x['approver'] is None and x['proposal']=='PROPOSED'
           for x in status['coordination'].values())
assert status['A1']['candidate_runs']==0 and len(status['A1']['layers'])==4
assert set(status['A1']['layers'].values())=={'BLOCKED'}
assert run('../summarize.py')==(here/'../receipts/summary.json').read_bytes()
print(run('../verify.py').decode().strip())
a=read('audit.json')
assert a.pop('software')['files']==216
assert json.loads(run('audit.py'))==a
assert run('cost.py')==(here/'cost.json').read_bytes()
cost=read('cost.json')
assert cost['full']==status['planning_only']['full']
assert cost['exact']['2400'][0]==status['planning_only']['zero_event_minimum']
for io in [read('io-barrier.json'),json.loads(run('io_barrier.py'))]:
    assert len(io['trials'])==3
    for t in io['trials']:
        for k in ['wchar','rchar']:
            assert t['root_live'][k]<io['payload_B'] and t['root_zombie'][k]<io['payload_B']
            assert t['root_reaped'][k]-t['root_zombie'][k]-1==t['child_live'][k]+int(k=='rchar')
            assert t['child_live'][k]==io['payload_B']+(8 if k=='wchar' else 0)
links=0
for doc in here.glob('*.md'):
    for url in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
        if url.startswith('https://github.com/'):
            assert re.search('/(tree|blob|commit)/[a-f0-9]{40}(/|$)',url),url
        elif not url.startswith('https://'):
            assert (here/url.split('#')[0]).is_file(),url
        links+=1
print('closure hashes, local links and GitHub pin syntax, archive, 3+3 I/O trials, cost model OK',links,'links')
