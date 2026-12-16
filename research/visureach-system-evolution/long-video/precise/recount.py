"""Recompute paired timing summaries and guard archived correctness claims."""
from pathlib import Path
import json
from statistics import median
import sys

HERE=Path(__file__).resolve().parent

def integrity_complete(row):
    # Only source-native visual retrieval here; no claim of audio QA.
    return row['planned']==row['originals_delivered']==row['independent_passes']==row['exact_pts_checks']

def per_request(row):
    e=row['events'];d=row['delivery'];v=row['verification']
    dd=row['proof_diagnostics']
    return dict(
        delivery_decoded=sum(m['decoded'] for m in d), independent_decoded=sum(m['decoded'] for m in v),
        png_outputs=sum(m['encoded'] for m in d+v), chosen_originals=row['originals_delivered'],
        delivery_attempts=e.count('seek_attempt'), delivery_accepted=e.count('seek_accepted'),
        delivery_fallbacks=e.count('seek_attempt')-e.count('seek_accepted'),
        delivery_success_ratio=e.count('seek_accepted')/e.count('seek_attempt') if e.count('seek_attempt') else None,
        initial_sequential=sum(x['seconds'] is None for x in d) -
            (e.count('seek_attempt')-e.count('seek_accepted')),
        proof_attempts=sum(x['event']=='attempt' and x['seek'] for x in dd),
        proof_pts_ok=sum(x['event']=='checked' and x['seek'] for x in dd),
        proof_single_fallbacks=max(0,len(v)-sum(x["event"]=="attempt" for x in dd)) if dd else 0,
        independent_pass=row['independent_passes'],
        pts_exact=row['exact_pts_checks'],
        verify_processes=len(v))

def check(p):
    x=json.loads(p.read_text())
    passed=[r for r in x['rows'] if not r.get('failure')]
    failed=[r for r in x['rows'] if r.get('failure')]
    assert x.get('external_oracle') is True
    assert len({r['output_sha'] for r in passed})==1
    assert all(integrity_complete(r) for r in passed)
    if 'sha256' in x:
        assert all(r['source']==x['sha256'] and [i['source_frame'] for i in r['images']]==x['ids'] for r in passed)
        if x['repeats']==2:
            first=[r['arm_position'] for r in x['rows'] if r['repeat']==0]
            second=[r['arm_position'] for r in x['rows'] if r['repeat']==1]
            assert first==list(reversed(second))
    by={}
    for r in passed:
        case=(r['arm'],r['proof'], r.get('neighbor_fault',r.get('fault') is not None))
        if case[2]:
            assert r['events'].count('seek_attempt')>r['events'].count('seek_accepted')
        info=per_request(r)|dict(wall_s=r['wall_s'],cpu_s=r['cpu_s'], peak_rss_mib=r['sampled_tree_peak_rss_bytes']/2**20,
             io_block_bytes=r['io']['read_bytes'],io_rchar=r['io']['rchar'],task_iowait_s=r['task_iowait_s'],
             cpu_one_core_percent=r['one_core_cpu_percent'], max_threads=r['max_sampled_ffmpeg_or_ffprobe_process_threads'],
             max_ffmpeg_concurrency=r['max_sampled_concurrent_ffmpeg_processes'])
        by.setdefault(str(case),[]).append(info)
    info={}
    for k,rows in by.items():
        info[k]={'raw':rows,'median':{m:(median(vals) if len(vals)==len(rows) else None)
                                    for m in rows[0] if (vals:=[r[m] for r in rows if r[m] is not None])}}
    return dict(independent_external_oracle=True,requests_completed=len(passed),requests_failed=len(failed),
                delivered_originals=sum(r['originals_delivered'] for r in passed), arms=info)

if __name__=='__main__':
    paths=[HERE/n for n in sys.argv[1:]] or sorted(list(HERE.glob('*opening.json'))+list(HERE.glob('*proof.json'))+
             [p for p in (HERE/'neighbor.json',HERE/'short-fault.json') if p.exists()])
    print(json.dumps({p.name:check(p) for p in paths},indent=2))
