"""Verify the default B arm's closed #298 reports against pinned native seals.

Reads only aggregate reports, never video. Not a substitute for the original
worker's independent source decode/verification or an incomplete-run recovery.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os

PIN = '19a1d2fba4fe6c7ae41ff34d4053dcbd3c76d47a4bab0561d7af92ef31f1d25e'


def expected():
    root = Path(os.environ.get('URO5_RESEARCH',Path(__file__).resolve().parents[2]))
    raw = (root/'uro-05/results/298-joint.json').read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('unexpected URO-05 baseline')
    prior = json.loads(raw)
    q = prior['request']
    s = q['lifecycle']
    logical = sum(v for k,v in s.items() if k.endswith('_stored_bytes'))
    alias = s['proposal_stored_bytes']//2
    hot = sum(s[a+'_stored_bytes'] for a in ('R3','R4'))
    n = sum(q['details']['relation_rows'].values())
    rows = n+q['details']['spatial']+q['measurement']['evolution_records']
    return prior,dict(proposal_alias_bytes=alias,proposal_aliases=n,hot_peak_payload=hot,
                      db_bytes=logical-alias-hot,live_route_index_payload=rows*48,
                      hot_read_bytes=s['R3_read_bytes']+s['R4_read_bytes'])


def verify(report,prior,ledger):
    def require(val,key):
        if not val:
            raise ValueError(f'B #298 validation failed: {key}')
    require(report['status']=='complete' and report['variant']=='B','status or arm')
    for k in ('input_sha','frames'):
        require(report[k]==prior[k],k)
    now,ref = report['request'],prior['request']
    for k in ('normalized','checks','attestation','verification','semantic_status','details','local','bounds'):
        require(now[k]==ref[k],k)
    for k,v in ref['native_files'].items():
        if k.startswith('c4/'):
            require(now['native_files'][k]==v,k)
    for k in ('dacf_edges','dacf_frames','full_frames','relation_frames','relation_roots','evolution_records'):
        require(now['measurement'][k]==ref['measurement'][k],k)
    stats = now['lifecycle']
    for k,v in ref['lifecycle'].items():
        if k in ('routes','gzip') or k.endswith(('_stored_bytes','_read_bytes','_last_use','_unwitnessed')):
            require(stats[k]==v,k)
    for k,v in ledger.items():
        require(stats[k]==v,k)
    require(stats['db_bytes']==sum(v for k,v in stats.items() if k.endswith('_cold_written')),'cold writes')
    for a,c in (('hot_peak_payload','hot_limit'),('meta_peak_payload','meta_limit'),
                ('read_cache_peak_blocks','read_cache_pages')):
        require(stats[a]<=stats[c],c)
    pages = now['pages']
    require(pages['pairs_planned']==pages['pairs_done']==3818 and pages['closed'],'pair coverage')
    return dict(normalized=now['normalized'],log_pread_bytes=stats['log_pread_bytes'],
                requested=stats['cold_requested'],raster_pread_bytes=pages['spool_read_bytes'],
                metadata_peak=stats['meta_peak_payload'],matched=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('reports',nargs='*',type=Path)
    a = p.parse_args()
    prior,ledger = expected()
    print(json.dumps(dict(expected=ledger,verified={
        str(f.name):verify(json.loads(f.read_bytes()),prior,ledger) for f in a.reports
    }),indent=2))
