"""Verify URO-04 packaged research receipts and exact public parent."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
BASE='8f3dd855932ae80f082a38c074407b69b2e475d7'
BASE_TREE='b50eedc4a43e9318a083bb7f58c8555442f9d20b'

def read(name): return json.loads((HERE/name).read_text())
def jsonl(name): return [json.loads(s) for s in (HERE/name).read_text().splitlines() if s.strip()]
def git(*args): return subprocess.check_output(['git','-C',REPO,*args],text=True).strip()

def content():
    d={}
    for p in sorted(HERE.rglob('*')):
        if not p.is_file() or p.name=='MANIFEST.json' or '__pycache__' in p.parts: continue
        name=p.relative_to(HERE).as_posix()
        b=p.read_bytes()
        assert p.suffix in {'.py','.md','.json','.jsonl','.js','.sh'} and not p.is_symlink()
        assert 0<len(b)<1024**2 and b'\x00' not in b
        b.decode('utf-8')
        assert not re.search(rb'(gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{30,}|-----BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY-----)',b)
        d[name]=sha256(b).hexdigest()
    return d

def acceptance():
    b=read('streaming/five-lengths.json')
    assert [r['cohort'] for r in b]==[5,15,30,50,60]
    assert all(r['state']=='ok' and r['raster_count']==r['telemetry']['decoded']==r['cohort']*60*25
          and r['edges']==r['raster_count']-1 and r['owned_payload_bound_bytes']==806400
          and r['retained_pixel_cache_bytes']==r['retained_pixel_spool_bytes']==0 for r in b)
    real=read('streaming/real-644.json')
    assert len(real)==1 and real[0]['state']=='ok' and real[0]['raster_count']==76185
    assert real[0]['edges_canonical_concat_sha256']=='75a0d30e11d9f4b29d85a861930752487475320a89fe4c40fba4a123a4d31ee4'
    a=read('streaming/real-parity.json')
    assert [r['mode'] for r in a]==['stock','stream','stream','stock']
    assert len({(r['raster_count'],r['frame_sha256'],r['edge_sha256']) for r in a})==1
    store=read('streaming/spool-60min.json')
    assert store['store_only_not_relations'] is True and store['decode']['decoded']==90000
    assert store['spool_closed'] and store['temporary_directory_removed']
    assert store['cache_stats']['frames']==90000 and store['cache_stats']['raw_cache_peak_bytes']==1843200
    assert store['cache_stats']['spool_bytes']==20736000000 and store['cache_stats']['pairs_done']==0
    r=jsonl('relations/paired.jsonl')
    assert [x['mode'] for x in r]==['resident','window','window','resident']
    assert len({x['normalized'] for x in r})==1 and all(x['status']=='complete' for x in r)
    assert all(x['measurement']['full_frames']==51 and x['measurement']['evolution_records']==52 for x in r)
    proofs=sorted((HERE/'proof').glob('*proof.json'))
    assert len(proofs)>=2
    slots=0
    for p in proofs:
        x=json.loads(p.read_text());rows=x['rows']
        assert x['state']=='complete' and x['external_oracle']
        assert len(rows)==4 and len({z['normalized'] for z in rows})==1
        assert [z['order'] for z in rows]==list(range(4))
        assert all(z['out']['proof_count']==len(z['out']['images'])==4 and
                   z['measurement']['evolution_records']==52 for z in rows)
        slots+=sum(z['out']['proof_count'] for z in rows)
    ttl=read('proof/clock-expiry.json')
    assert ttl['external_oracle'] and len(ttl['rows'])==2
    warm,expired=ttl['rows']
    assert not warm['expired_injected'] and expired['expired_injected']
    assert warm['default_ttl_ns']==expired['default_ttl_ns']==300_000_000_000
    assert warm['images']==expired['images'] and warm['proof_count']==expired['proof_count']==3
    assert warm['mcp']['starts'].count('imported_clock')==1 and expired['mcp']['starts'].count('clock')==1
    assert expired['cache']['expired']==expired['cache']['misses']==1
    stopped_long,=jsonl('relations/natural381.jsonl')
    assert stopped_long['status']=='stopped' and stopped_long['cause']=='wall' and stopped_long['expected_frames']==8112
    assert stopped_long['completed_stages'][-1]['label']=='dacf'
    r298,=jsonl('relations/retry298.jsonl')
    assert r298['input_sha']=='70eceac669f198c10a4b7da216ed2fdb58c0bfe5a39a2a7bd56207e91b5d3fc6'
    if r298['status']=='complete':
        assert r298['measurement']['full_frames']==r298['measurement']['relation_frames']==1156
        assert r298['measurement']['dacf_edges']==1155 and r298['measurement']['evolution_records']==236
        assert r298['mcp']['originals']==1 and r298['mcp']['starts'].count('clock')==1
        assert len(r298['native_files'])==10 and r298['verification']['sha256_rgb']==r298['attestation']['rgb']
    return dict(length_controls=5,capacity_rasters=90000,paired_checked_proof_slots=slots,expiry_control_slots=6,
                short_natural=r298['status'],long_natural='not completed')

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--freeze',action='store_true')
    a.add_argument('--committed',action='store_true');x=a.parse_args()
    if not __debug__: raise SystemExit('assertions must be enabled')
    p=HERE/'MANIFEST.json'
    manifest=dict(schema='visureach-uro-04-v1',status='PARTIAL',base_commit=BASE,base_tree=BASE_TREE,files_sha256=content())
    if x.freeze: p.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
    assert json.loads(p.read_bytes())==manifest
    results=dict(status='PARTIAL',manifest_files=len(manifest['files_sha256']),**acceptance())
    if x.committed:
        assert git('rev-parse','HEAD^')==BASE and git('rev-parse',BASE+'^{tree}')==BASE_TREE
        prefix=HERE.relative_to(REPO).as_posix()+'/'
        changed=git('diff','--name-status',BASE,'HEAD').splitlines()
        assert len(changed)==len(manifest['files_sha256'])+1 and all(l.startswith('A\t'+prefix) for l in changed)
        assert git('rev-parse','HEAD:video_observer_offline060')==git('rev-parse',BASE+':video_observer_offline060')
        results['commit']=git('rev-parse','HEAD')
    print(json.dumps(results,indent=2))
