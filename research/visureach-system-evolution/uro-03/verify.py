"""Validate collected evidence and exact research-only Git ancestry."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
BASE='960f806af62e8410dd8e60a48c29f384caa1001d'

def need(ok, why):
    if not ok: raise ValueError(why)

def read(rel):
    return json.loads((HERE/rel).read_text())

def git(*args):
    return subprocess.check_output(['git','-C',REPO,*args],text=True).strip()

def sums():
    out={}
    for f in sorted(HERE.rglob('*')):
        if not f.is_file() or f.name=='MANIFEST.json' or '__pycache__' in f.parts: continue
        need(f.suffix in {'.py','.js','.json','.md'}, 'unexpected media or scratch file '+f.name)
        out[str(f.relative_to(HERE))]=hashlib.sha256(f.read_bytes()).hexdigest()
    return out

def semantic_checks():
    samples=read('academic/videomme_sample.json')
    ids={r['video_id'] for r in samples['selection']}
    need(len(ids)==20 and sum(len(r['questions']) for r in samples['selection'])==60,'bad sample seal')
    windows=read('academic/videomme_windows.json')['rows']
    need({x['video_id'] for x in windows}==ids,'window sample coverage mismatch')
    windows_ok=0
    for w in windows:
        if w.get('exact'):
            a,b=sorted(w['arms'],key=lambda ar:ar['cap'])
            need(a['outputs_sha256']==b['outputs_sha256'] and a['pts_rows']==b['pts_rows']
                 and a['analyzed_support']==b['analyzed_support']==26
                 and a['returned_rasters']==26 and b['returned_rasters']==21
                 and a['evidence_disclosed']==b['evidence_disclosed']==0,'sparse window mismatch')
            windows_ok+=1
        else: need(w.get('blocked') or any(t.get('blocked') for t in w['arms']), 'missing outcome')
    academic=read('academic/videomme_resource.json')
    need(academic['baseline']==BASE and academic['full_dataset'] is False and academic['answers']==0
         and {x['video_id'] for x in academic['results']}<=ids,'QA/resource confusion')
    rows=read('integrated_results.json')['rows']
    need(len(rows)==8 and len({r['normalized_sha'] for r in rows})==1,'combined output drift')
    for r in rows:
        c=r['counts']; m=r['mcp']
        need(c['full_frames']==c['dacf_frames']==c['relation_frames']==17
             and c['evolution_records']==28 and c['roi_support']==34 and c['roi_dimensions']==6
             and c['independent_delivery']==c['independent_verification']==m['originals']==1,
             'support shrank or evidence mixed')
        need(c['analysis_plane_outputs']==(51 if r['mode'] in {'both','raster'} else 85)
             and m['index_starts']==int(r['mode'] not in {'both','clock'})
             and len(m['decoded'])==2,'resource count or independent proof drift')
    need(read('academic/protocols.json')['policy']['target_unique_videos_each']==20,'changed request scope')
    return dict(frozen_video_mme=len(ids),exact_video_mme_window_pairs=windows_ok,
                complete_q6_calibration_pairs=sum(x.get('equivalent') is True for x in academic['results']),
                composed_requests=len(rows))

def verify(committed=False):
    a=read('MANIFEST.json')
    need(a['status']=='PARTIAL' and a['baseline']==BASE and a['files_sha256']==sums(),'manifest mismatch')
    out=semantic_checks()
    if committed:
        need(git('rev-parse','HEAD^')==BASE,'wrong parent')
        changes=git('diff','--name-status',BASE,'HEAD').splitlines()
        prefix=HERE.relative_to(REPO).as_posix()+'/'
        need(all(x.startswith('A\t'+prefix) for x in changes)
             and len(changes)==len(a['files_sha256'])+1,'nonresearch modification/untracked result')
        need(git('rev-parse','HEAD:video_observer_offline060')==git('rev-parse',BASE+':video_observer_offline060'),
             'native product tree changed')
        out['commit']=git('rev-parse','HEAD')
    return dict(status=a['status'],files=len(a['files_sha256']),**out)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--freeze',action='store_true')
    p.add_argument('--committed',action='store_true');a=p.parse_args()
    if a.freeze:
        (HERE/'MANIFEST.json').write_text(json.dumps(dict(schema='uro-03-research-v1',
              baseline=BASE, status='PARTIAL', qcsf6_status='PARTIAL',
              files_sha256=sums()),indent=2)+'\n')
    print(json.dumps(verify(a.committed),indent=2))
