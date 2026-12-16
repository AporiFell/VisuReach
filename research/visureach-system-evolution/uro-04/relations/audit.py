"""Audit archived checks and derive descriptive statistics. No model or media access."""
from hashlib import sha256
from pathlib import Path
from statistics import median
import json

HERE = Path(__file__).resolve().parent
MIB = 2**20
LABELS = ['grid','full','dacf','relations','fine','fine','original+verify']

def lines(name):
    return [json.loads(row) for row in (HERE/(name+'.jsonl')).read_bytes().splitlines()]

def assert_complete(d):
    m = d['measurement']
    n = d['expected_frames']
    assert d['status']=='complete' and [s['label'] for s in d['stages']]==LABELS
    assert m['full_frames']==m['dacf_frames']==m['relation_frames']==n
    assert m['dacf_edges']==n-1
    assert d['details']['dimensions']==['D1','D2','D3','D4','D5','D6']
    assert m['fine_calls']==2 and all(r['dimensions']>0 for r in d['local'])
    assert d['semantic_status']=='UNKNOWN' and d['mcp']['originals']==1
    v,a = d['verification'],d['attestation']
    assert v['source']==d['input_sha'] and v['semantic_support']=='requires_independent_review'
    assert v['sha256_rgb']==a['rgb'] and v['ordinal']==a['source_frame']
    assert v['time_base']==a['time_base'] and v['pts']==a['pts'] and v['stream']==0
    assert len(d['mcp']['decoded'])>=2 and d['mcp']['decoded'][-1]['seconds'] is None
    assert d['mcp']['decoded'][-1]['encoded']==1
    checks = d['checks']
    assert len(checks)==16 and set(['c4/routes.json','c4/measurements.json.gz','c4/relations-receipt.json']) <= set(checks)
    wire = json.dumps([checks,v,a],allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    assert sha256(wire).hexdigest()==d['normalized']
    if d['mode']=='window-native-hash':
        native=d['native_files']
        assert set(native)=={k for k in checks if '/' in k}
        assert all(entry['length']>0 and len(bytes.fromhex(entry['sha256']))==32 for entry in native.values())
        assert native['c4/routes.json']['sha256']==checks['c4/routes.json']
    if d['mode'] in ('window','window-native-hash'):
        p=d['pages']
        assert p['closed'] and p['step']=='returned' and p['frames']==n
        assert p['pairs_planned']==p['pairs_done']==m['relation_roots']
        assert p['across_pages']>0 and p['spatial_windows_done']==m['full_windows']
        assert p['spool_bytes']%n==0
        assert p['capacity']==8 and p['raw_cache_peak_bytes']<=8*(p['spool_bytes']//n)
        assert p['photo_cache_peak_bytes']<=24*(p['spool_bytes']//n)
    else:
        assert d['mode']=='resident' and not d['pages']

def summary(arm):
    return dict(
        n=len(arm),
        wall_s=round(median(r['launch_wall'] for r in arm),3),
        cpu_s=round(median(r['cpu_with_monitor'] for r in arm),3),
        tree_peak_mib=round(median(r['tree_peak_rss'] for r in arm)/MIB,2),
        relations_wall_s=round(median(r['stages'][3]['wall'] for r in arm),3),
        decoded=[sum(x['decoded'] for x in r['legs']+r['mcp']['decoded']) for r in arm],
        analysis_emitted=[sum(x['emitted'] for x in r['legs']) for r in arm])

def abba(name):
    rows=lines(name)
    assert [d['order'] for d in rows]==[0,1,2,3]
    assert [d['mode'] for d in rows]==['resident','window','window','resident']
    for d in rows:
        assert_complete(d)
        assert d['normalized']==rows[0]['normalized']
    a,b,c,e = rows
    return dict(
        frames=a['expected_frames'], roots=a['measurement']['relation_roots'],
        evolution=a['measurement']['evolution_records'], normalized=a['normalized'],
        resident=summary([a,e]), window=summary([b,c]), pages=b['pages'],
        paired_wall_delta_s=[round(y['launch_wall']-x['launch_wall'],3) for x,y in ((a,b),(e,c))],
        paired_cpu_delta_s=[round(y['cpu_with_monitor']-x['cpu_with_monitor'],3) for x,y in ((a,b),(e,c))])

def attempt(name):
    d,=lines(name)
    if d['status']=='complete':
        assert_complete(d)
        return dict(status=d['status'],metrics=summary([d]),pages=d['pages'],
                    roots=d['measurement']['relation_roots'],evolution=d['measurement']['evolution_records'])
    stages = [x['label'] for x in d['completed_stages']]
    assert d['status']=='stopped' and d['cause'] in ('rss','wall')
    assert stages==LABELS[:len(stages)]
    if len(stages)<len(LABELS):
        assert d['last_stage']==LABELS[len(stages)]
    else:
        assert d['last_stage'] in ('original+verify','audit')
    return dict(status=d['status'], cause=d['cause'],last_returned=stages[-1] if stages else None,
                active=d['last_stage'] if stages!=LABELS else 'post-dispatch; precise line unknown', sampled_wall_s=round(d['launch_wall'],3),
                sampled_cpu_s=round(d['cpu_with_monitor'],3), tree_peak_mib=round(d['tree_peak_rss']/MIB,2),
                last_page_snapshot=d['pages'])

def main():
    overlay,=lines('overlay')
    assert_complete(overlay)
    a=abba('paired')
    assert overlay['normalized']==a['normalized']
    assert overlay['pages']['spill_type'] not in ('tmpfs','ramfs')
    assert overlay['details']['evolution_across_eight']>0
    partial_windows=lines('windows381')
    rec,=lines('natural381')
    assert partial_windows and [w['window'] for w in partial_windows]==list(range(len(partial_windows)))
    assert all(w['source_sha']==rec['input_sha'] and w['total']==rec['expected_frames']
               and w['channels']==overlay['details']['dimensions'] for w in partial_windows)
    # Audit the two encoding conventions using a control that saw identical bytes.
    cross=json.loads((HERE/'hash_check.json').read_bytes())
    original=lines('paired')[0]
    assert cross['source_sha']==original['input_sha'] and cross['normalized']==a['normalized']
    writer_order=dict(original['checks'])
    assert cross['total_checks_matched']==len(writer_order)==16
    for key,entry in cross['checked'].items():
        assert entry['sorted_keys']==writer_order[key] and entry['length']>0
        writer_order[key]=entry['writer_order']
    check=json.dumps([writer_order,original['verification'],original['attestation']],
                     allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    assert sha256(check).hexdigest()==cross['native_hash_mode']
    counts=json.loads((HERE/'counts381.json').read_bytes())
    assert counts['receipt.json']['measurements']==counts['scan.json']['frames']==rec['expected_frames']
    assert counts['scan.json']['edges']==rec['expected_frames']-1
    assert len(rec['traversal_logs'])==3 and all(r['decoded']==r['emitted']==rec['expected_frames']
                                                for r in rec['traversal_logs'])
    prior,=lines('natural298')
    r=json.loads((HERE/'receipt298.json').read_bytes())
    stat=r['receipt']
    assert stat['source_sha256']==prior['input_sha'] and stat['raster_count']==prior['expected_frames']
    assert stat['unique_comparison_roots']==prior['pages']['pairs_done']==prior['pages']['pairs_planned']
    result=dict(generated=a,natural_derivative=abba('excerpt'),
                overlay_evolution_across_eight=overlay['details']['evolution_across_eight'],
                returned_window_files_381=len(partial_windows),natural381=attempt('natural381'),
                natural298=attempt('natural298'))
    failure=json.loads((HERE/'failed_clock.json').read_bytes())
    expired=json.loads((HERE/'expiry.json').read_bytes())
    assert failure['status']=='FAILED' and failure['final_proof_receipt'] is None
    assert failure['observed_relation_receipt_sha256']==r['sha256']
    assert expired['normalized']==a['normalized'] and expired['clock_reuse']['expired']==1
    assert expired['mcp']['starts'].count('clock')==1 and expired['mcp']['index_starts']==0
    assert expired['verification']==original['verification'] and expired['attestation']==original['attestation']
    retry,=lines('retry298')
    assert retry['input_sha']==prior['input_sha'] and retry['mode']=='window-native-hash'
    result['retry298']=attempt('retry298')
    if retry['status']=='complete':
        assert retry['measurement']['evolution_records']==stat['evolution_records']
        assert retry['clock_reuse']['expired']==1 and retry['mcp']['starts'].count('clock')==1
        assert retry['mcp']['index_starts']==0
        assert [x['frames'] for x in retry['local']]==[1156,256]
        assert retry['native_files']['c4/routes.json']['length']==r['sizes']['routes.json']
        assert retry['native_files']['c4/relations-receipt.json']['sha256']==r['sha256']
        result['retry298']['same_raw_relation_receipt']=True
    print(json.dumps(result,sort_keys=True,indent=2))

if __name__=='__main__':
    main()
