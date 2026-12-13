"""Validate published or fresh receipts and recompute tables. Python 3.10+."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import sys

from pcm import sha, canonical, CASES, RATE, OUT, BLOCK, HALO, filt
from fractions import Fraction as Q


def summarize(pcm, worker):
    for item, name in ((pcm, 'pcm.py'), (worker, 'worker.py')):
        assert item['script_sha256'] == sha(Path(__file__).with_name(name).read_bytes())
    assert not pcm['errors'] and len(pcm['runs']) == 10
    assert (pcm['block'], pcm['halo'], pcm['output_rate']) == (BLOCK, HALO, OUT)
    print('control errors in samples:', [x['samples'] for x in pcm['no_halo_controls']])
    for proc, ns in pcm['start_exit_ns'].items():
        print(proc, 'start+exit median ms', median(ns)/1e6)
    for field in ['probe_ns', 'hash_ns']:
        print(field, 'median ms', median(r[field] for r in pcm['runs'])/1e6)
    groups, cases, receipts = defaultdict(list), defaultdict(list), {}
    for run in pcm['runs']:
        assert run['source'] == pcm['source'] and run['clock'] == pcm['clock']
        arm = run['arm']
        assert len(run['rows']) == len(CASES)*2
        filled = set()
        for i, rec in enumerate(run['rows']):
            name, track, cfg, lo, hi = CASES[i%len(CASES)]
            assert (name, track, cfg) == (rec['name'], rec['stream'], rec['config'])
            assert [lo, hi] == rec['output']
            assert [str(Q(t*3-1, RATE)) for t in (lo, hi)] == rec['request']
            assert rec['sha256'] == rec['reference_sha256']
            core = {k:v for k,v in rec.items() if k not in ('receipt','wall_ns','cpu_us','reference_sha256')}
            assert sha(canonical(core)) == rec['receipt']
            assert receipts.setdefault((arm,i), rec['receipt']) == rec['receipt']
            assert receipts.setdefault(name, rec['sha256']) == rec['sha256']
            assert rec['phase'] == ('empty_start' if i < len(CASES) else 'replay')
            valid = 0
            needed = set()
            for part in rec['valid']:
                a,b = pcm['epochs'][str(track)][part['epoch']]
                key = sha(canonical([pcm['source'],track,pcm['clock'],'1/48000',a,b,part['epoch'],
                                     run['build'],filt(cfg),'pcm-v1',BLOCK,HALO,OUT]))
                assert key == part['key']
                x,y = max(lo*3,a), min(hi*3,b)
                assert [x,y] == part['pts'] and part['local'] == [x//3-lo,y//3-lo]
                valid += (y-x)//3
                needed.update((key,k) for k in range((x-a)//3//BLOCK, ((y-a)//3+BLOCK-1)//BLOCK))
            assert hi-lo == rec['padding']+valid
            if arm == 'C':
                assert (rec['hit'],rec['miss']) == (len(needed&filled),len(needed-filled))
                assert sum((c['core_pts'][1]-c['core_pts'][0])//3 for c in rec['calls']) == BLOCK*rec['miss']
                filled.update(needed)
                assert rec['cache_bytes'] == 2*BLOCK*len(filled)
            else:
                assert not rec['cache_bytes'] and len(rec['calls']) == len(rec['valid'])
            for call in rec['calls']:
                assert call['filter_in'] == call['feed_pts'][1]-call['feed_pts'][0] == 3*call['out']
            cases[arm,rec['phase'],name].append(rec['wall_ns']/1e6)
        for phase in ['empty_start','replay']:
            rows = [r for r in run['rows'] if r['phase']==phase]
            calls = [c for r in rows for c in r['calls']]
            groups[arm,phase].append(dict(pair=run['pair'], wall=sum(r['wall_ns'] for r in rows)/1e6,
                cpu=sum(r['cpu_us'] for r in rows)/1e3, calls=len(calls),
                **{k:sum(c[k] for c in calls) for k in ('graph_in','filter_in','out')},
                requested=sum(r['output'][1]-r['output'][0] for r in rows),
                **{k:sum(r[k] for r in rows) for k in ('hit','miss','padding')},
                cache=rows[-1]['cache_bytes']))
    for key, vals in groups.items():
        assert sorted(v['pair'] for v in vals)==list(range(5))
        print(key, 'medians', {k:median(r[k] for r in vals) for k in vals[0] if k!='pair'})
        print('wall ms', [round(v['wall'],4) for v in vals])
    print('case, empty I/C, replay I/C (median ms)')
    for name,*_ in CASES:
        print(name,*[round(median(cases[a,p,name]),4) for p in ['empty_start','replay'] for a in 'IC'])
    for arm in 'IC':
        vals = [r['peak_kib_self_and_max_child'] for r in pcm['runs'] if r['arm']==arm]
        print(arm,'max RSS KiB parent / max child',*[max(x) for x in zip(*vals)])
    for m in ('wall','cpu','calls','graph_in','filter_in','out'):
        i,c = (median(r[m] for r in groups[a,'empty_start']) for a in 'IC')
        print(m,'first pass reduction %',round((1-c/i)*100,3))
    for mode in ['fresh','resident']:
        data = [r for p in worker['pairs'] for r in p if r['mode']==mode]
        assert len(data)==5
        times = [r['wall_ns']/1e6 for r in data]
        print(mode,'sequence median ms', median(times),'raw',times,'loads',sum(r['loaded'] for r in data[0]['rows']))
    for a,b in worker['pairs']:
        assert [r['result'] for r in a['rows']] == [r['result'] for r in b['rows']]
    print('controls', [s[2]['state'] for s in worker['controls']])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    inputs = sys.argv[1:] or ['pcm-receipts.json', 'worker-receipts.json']
    summarize(*(json.loads(Path(p).read_bytes()) for p in inputs))
