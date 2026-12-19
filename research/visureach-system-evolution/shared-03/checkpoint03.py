"""No media, credentials or API calls. Validate admission, exact outputs and published costs."""
from argparse import ArgumentParser
from hashlib import sha256
import json

from curves03 import figure
from summarize03 import CASES, HERE, RESULTS, load, observed, read, tables


def validate_controls(folder, data, refs):
    tests = list(read(folder/'controls.jsonl'))
    for case in (*CASES, 'CFR', 'VFR', 'offset', 'openB', 'other'):
        pos, = [r for r in tests if r.get('case') == case and r['kind'] == 'ordered']
        neg, = [r for r in tests if r.get('case') == case and r['kind'] == 'future_hint']
        trial = pos['events'][-1]
        assert trial['kind'] == 'bounded' and not trial['reject']
        assert trial['requested'] == len(pos['targets']) and trial['windows'] < len(pos['targets'])
        assert neg['events'][-2]['reject'] and neg['events'][-1]['kind'] == 'walk'
        assert 0 < trial['decoded'] <= trial['cap']['frames'] <= 1536
        assert 0 < trial['packets'] <= trial['cap']['packets']
        assert pos['targets'] == sorted(set(pos['targets'])) and pos['targets'][0] == 0
    faults, = (r for r in tests if r['kind'] == 'faults')
    assert faults['exact_walk'] and faults['invalid_rejected'] == 5
    assert faults['faults'] == dict(pixels='pixels', pts='pts_key_or_shape', deadline='deadline',
                                    order='order_or_count', budget='limits')
    mid, = (r for r in tests if r['kind'] == 'middle')
    assert mid['case'] == '644' and mid['events'][-1]['requested'] == 14
    assert mid['events'][-1]['reject'] is None and mid['events'][-1]['decoded'] == 60
    cold = json.loads((folder/'cold.json').read_text())
    bad = cold['events'][-2]
    assert cold['bad_hint_seconds'] == 8 and bad['reject'] and bad['decoded'] == 1
    prior = list(read(HERE.parent/'shared-02/results/seek644.jsonl'))[-1]
    assert cold['walk_seal'] == prior['raster_seal']
    assert cold['result'] == data['644']['parity'][3][7][1]
    assert bad['packets'] == 2 and cold['events'][-1]['kind'] == 'walk'
    assert cold['events'][-3]['decoded'] == 65 and not cold['events'][-3]['reject']
    plugin = {}
    verified_stdio = 0
    for case, filename in [('381','mcp.json'), ('644','mcp644.json')]:
        mcp = json.loads((folder/filename).read_text())
        a, b = mcp['arms']
        assert mcp['rejected_previous_task'] and a['verified'] == b['verified'] == 2
        assert a['profile'] == 'B' and b['profile'] == 'G' and a['case'] == b['case'] == case
        assert all(a[k] == b[k] for k in ('tools','attachments','originals','outputs'))
        assert len(a['attachments']) == len(a['originals']) == 2 and len(a['outputs']) == 5
        assert a['outputs'][1] == a['outputs'][2]
        assert a['outputs'][:2] == [r[1] for r in data[case]['parity'][3][6:8]]
        assert (a['originals'][0] == a['originals'][1]) == (
            data[case]['parity'][5][1] == 'SUPPORTED')
        plugin[case] = [a[k] for k in ('tools','outputs','originals','attachments')]
        for item in (a, b):
            scans = item['audit']['native']
            verified_stdio += item['verified']
            expected_legs = [1,1,1,1] if item['profile']=='B' else [2,1,1]
            assert [r['encoded'] for r in scans] == expected_legs
            assert all(r['errors'] == 0 and r['decoded'] > 0 for r in scans)
            events = item['audit']['media']
            assert any(r['kind'] == 'bounded' and not r['reject'] for r in events)
            seals, = [r for r in events if r['kind'] in ('fused','seals')]
            assert seals['bgr'] == refs[case]['bgr']
            assert (seals['kind'] == 'fused') == (item['profile'] == 'G')
    audit = list(read(folder/'audit.jsonl'))
    assert [x['mode'] for x in audit] == list('EGF')
    for r in audit:
        assert r['seals'] == [refs['298']['binding'], refs['298']['keys'],
                              data['298']['parity'][3][6][1]]
        assert sum(v['frames'] for v in r['launches']) == int(r['mode'] == 'E')
        assert sum(v['decoder'] for v in r['launches']) == 1

    # Host load can change both wall time and native decoder read-ahead.
    # Require the same evidence and the same bounded access decisions.
    for test in tests:
        for event in test.get('events', []):
            event.pop('wall', None)
    return verified_stdio, plugin, tests, audit, cold['accounting'], cold['walk_seal']


def check(write=False):
    data = load()
    refs = {v['case']: v for v in read(RESULTS/'certify.jsonl')}
    publications = {'TABLES.md': tables(RESULTS, data),
                    'observed.json': json.dumps(observed(RESULTS, data), ensure_ascii=False,
                                                indent=2, sort_keys=True)+'\n'}
    expected = {'644':'ACDBEFGBADCGFE', '381':'ADBCGFE', '298':'CBDAEFG',
                'H02':'ADBCFEG', 'H03':'CBDAGEF'}
    assert len({r['source'] for r in refs.values()}) == len(CASES)
    runs = edges = seeks = 0
    summary = {}
    for case, group in data.items():
        assert group['sequence'] == expected[case]
        publications[case+'.svg'] = figure(case, group)
        trials = len(group['sequence'])
        assert group['parity'][3][6][2] == refs[case]['frames']-1
        edges += trials * (refs[case]['frames']-1)
        runs += trials
        seeks += sum(r['seek'] for lane in group['lanes'].values() for r in lane)
        summary[case] = dict(arms=group['sequence'], frames=refs[case]['frames'],
                             stream=refs[case]['source'], clock=refs[case]['binding'],
                             ordered_bgr=refs[case]['bgr'], key_map=refs[case]['keys'],
                             pareto=group['front'], time_pss=group['time_pss'], rounds=12, parity=True)
    for name in ('H02', 'H03'):
        choice, verified = list(read(RESULTS/(name+'-source.jsonl')))
        assert choice['candidate'] == verified['candidate']
        assert verified['range_payload'] <= 12 << 20
        assert verified['sha256'] == refs[name]['source']
    controls = validate_controls(RESULTS, data, refs)
    recheck = validate_controls(RESULTS/'recheck', data, refs)
    assert controls == recheck, 'post-fix evidence drift'
    cache_count = cache_steps = 0
    for case in ('298', '381'):
        rows = list(read(RESULTS/('cache'+case+'.jsonl')))
        order = ['all','pixels','features','flows','tracks','roots']
        assert [r['drop'] for r in rows] == order + order[::-1]
        assert all(r['case'] == case and [s['op'] for s in r['steps']] ==
                   ['R0','R0','R0','R3','R4','R3','R4'] for r in rows)
        outcomes = [[s['result'] for s in r['steps']] for r in rows]
        assert all(x == outcomes[0] and len(x) == 7 for x in outcomes)
        cache_count += len(outcomes)
        cache_steps += sum(map(len, outcomes))
        assert outcomes[0][:5] == [r[1] for r in data[case]['parity'][3][:5]]
    for name, content in publications.items():
        target = RESULTS/name
        if write:
            target.write_text(content, encoding='utf-8')
        assert target.read_text(encoding='utf-8') == content, name+' drift'
    hashes = {}
    for f in sorted(HERE.rglob('*')):
        if not f.is_file() or '__pycache__' in f.parts or f.name == 'CHECKPOINT.json':
            continue
        body = f.read_bytes()
        assert f.suffix in ('.py','.sh','.mjs','.md','.json','.jsonl','.svg')
        if f.suffix in ('.json','.jsonl','.svg'):
            assert not any(x in body for x in (b'/workspace/',b'X-Amz-',b'data:image/',b'file://',
                                                b'<script',b'"mimeType":"image/png","data"'))
        hashes[str(f.relative_to(HERE))] = sha256(body).hexdigest()
    return dict(phase='Shared-03', status='RESEARCH ONLY', qcsf6='PARTIAL',
                baseline='387196564f1cfb7b6b3c15b2a8bf50c00f7c4737', main_architecture='D1',
                ew='323df669bb806984e18c25b3a75756504d646491',
                native_tree='3ab0ddd45badd4cc913182ca11a0706f5ea39953',
                measured_code='3556bd2f5996331d20c8b31649a3625a48053b20',
                rechecked_code='8890f4c477f426af1613ba1deb918e6f50ef332f',
                post_run_change='Guard missing, malformed or duplicate calibration records',
                media_in_git=False, model_calls=0, production_release=False,
                measurements=dict(natural_runs=runs, ordered_queries=runs*12,
                    complete_adjacent_edges=edges, bounded_analysis_batches=seeks,
                    verified_original_slots=2*runs, extra_stdio_verifications=controls[0],
                    local_cache_replays=cache_count, cache_queries=cache_steps),
                recheck=dict(stdio_verifications=recheck[0], cold=True, launches=True,
                              controls_equal=True, included_in_timings=False),
                scope='fixed tasks and original integrity only, no semantic QA',
                by_source=summary, sha256_by_file=hashes)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    parser = ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    manifest = check(args.write)
    output = HERE/'CHECKPOINT.json'
    if args.write:
        output.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2)+'\n')
    else:
        assert json.loads(output.read_text()) == manifest, 'checkpoint drift'
    print('Shared-03 / D1 / QCSF-6 PARTIAL', manifest['measurements'])
