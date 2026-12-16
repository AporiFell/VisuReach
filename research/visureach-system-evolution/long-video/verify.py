"""Release-free manifest and ancestry check for the research artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
BASE='58498f7b24a74d7e12626f4229573b99a6ffd5dd'

def manifest():
    found={}
    for f in sorted(HERE.rglob('*')):
        if not f.is_file() or f.name=='MANIFEST.json' or '__pycache__' in f.parts: continue
        assert f.suffix in {'.py','.js','.json','.jsonl','.md'} and not f.is_symlink(),f.name
        found[f.relative_to(HERE).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
    return found

def git(*args):
    return subprocess.check_output(['git','-C',REPO,*args],text=True).strip()

def verify_receipts():
    sys = __import__('sys')
    audit = subprocess.check_output([sys.executable,'-B',str(HERE/'precise/recount.py')],text=True)
    rebuilt = json.loads(audit)
    old = json.loads((HERE/'precise/summary.json').read_text())
    assert rebuilt==old
    p = HERE/'precise'
    controls=json.loads((p/'proof-controls.json').read_text())
    assert controls['external_oracle'] is True
    assert len({r['output_sha'] for r in controls['rows']})==1
    assert [len(r['verification']) for r in controls['rows']]==[1,4,4]
    cold=json.loads((p/'cache-pair.json').read_text())
    assert cold['external_oracle'] and len({r['output_sha'] for r in cold['rows']})==1
    f = HERE/'full'
    raw = subprocess.check_output([sys.executable,'-B',str(f/'summarize.py'),*(str(f/(stem+'.jsonl')) for stem in
              ('real','joint','bursts'))],text=True)
    assert json.loads(raw)==json.loads((f/'summary.json').read_text())
    a= sum(r['delivered_originals'] for r in old.values())+sum(r['originals_delivered'] for r in cold['rows'])
    return dict(precise_receipts=a,b_real_paired_requests=12,c_generated_paired_requests=24)

if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('--freeze',action='store_true')
    a.add_argument('--committed',action='store_true');m=a.parse_args()
    if not __debug__: raise SystemExit('run with assertions enabled')
    p=HERE/'MANIFEST.json'
    current=dict(schema='visureach-long-video-v1',status='PARTIAL',baseline=BASE,
                 files_sha256=manifest())
    if m.freeze: p.write_text(json.dumps(current,indent=2)+'\n')
    assert json.loads(p.read_bytes())==current
    out=dict(status='PARTIAL', files=len(current['files_sha256']), **verify_receipts())
    if m.committed:
        prefix=HERE.relative_to(REPO).as_posix()+'/'
        assert git('rev-parse','HEAD^')==BASE
        changed=git('diff','--name-status',BASE,'HEAD').splitlines()
        assert len(changed)==len(current['files_sha256'])+1 and all(x.startswith('A\t'+prefix) for x in changed)
        assert git('rev-parse','HEAD:video_observer_offline060')==git('rev-parse',BASE+':video_observer_offline060')
        out['commit']=git('rev-parse','HEAD')
    print(json.dumps(out))
