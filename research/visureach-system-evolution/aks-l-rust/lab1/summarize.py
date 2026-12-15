"""Reduce scored trials; no locator execution. Records use actual source identities."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from statistics import median
from run import ALL, SIX, ROLES, HERE
from verify import digest


def normalized(row, meta):
    return sorted((c['slot'], meta['pts'].index(c['pts']), c['native_xywh'], c['cue'],
                   c['tested'], c.get('tests'), c.get('pairs')) for c in row['result']['candidates'])


def addresses(r):
    return sorted((p['slot'], p['pts'], p['native_xywh']) for p in r['result']['candidates'])


def compact(row):
    r, c = row['result'], row['costs']
    identity = [row['source'], row['arm'], digest(r), r['reads'],
                ''.join('1' if slot in row['before']['hit_slots'] else '0' for slot in ROLES),
                ','.join(row['post']), row['readback_pixels']]
    costs = [*c['decode'], *c['locate'], c['worker_cpu_ns'], c['worker_peak_kib'],
             c['spawn_and_call_ns'], c['request_wall_ns'], *c['readback']]
    return identity, costs


def quality(rows):
    return dict(n=len(rows), complete=sum(r['before']['complete'] for r in rows),
                both=sum(r['before']['both_ports'] for r in rows),
                roles=dict(Counter(x for r in rows for x in r['before']['hit_slots'])),
                preserved=sum(r['before']['preserved'] for r in rows),
                excluded=sum(r['before']['false_exclusion'] for r in rows),
                exact_post=sum(r['post_exact'] for r in rows),
                excluded_post=sum(r['post_false_exclusion'] for r in rows),
                single_post=sum(len(r['post']) == 1 for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixtures', type=Path)
    parser.add_argument('scored', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    root, out = args.fixtures, args.output
    out.mkdir(exist_ok=True)
    links = json.loads((root/'links.json').read_bytes())
    mirrors = json.loads((root/'mirror_links.json').read_bytes())
    primary = sorted(links)
    with args.scored.open() as source:
        raw = [json.loads(line) for line in source]
    rows = {(r['source'], r['arm']): r for r in raw}
    assert len(rows) == len(raw) == 112*(11+3*6)
    meta = {p.stem: json.loads(p.read_bytes()) for p in root.glob('**/input/*.json')}
    oracle = {p.stem: json.loads(p.read_bytes()) for p in (root/'oracle').glob('*.json')}
    visible = [s for s in primary if oracle[s]['oracle']['route_identifiable']]
    masked = [s for s in primary if s not in visible]
    assert (len(visible), len(masked)) == (96, 16)
    families, sizes, gaps = {}, {}, {}
    for s in primary:
        label = oracle[s]
        frames = label['oracle']['witnesses']
        sizes[s] = frames[0]['native_xywh'][2]
        pts = sorted(p['pts'] for p in frames)
        gaps[s] = max(b-a for a, b in zip(pts, pts[1:])) * Fraction(*meta[s]['time_base'])
        for w in label['worlds']:
            families.setdefault(label['family'], {})[w['name']] = s
    longest = sorted(set(gaps.values()), reverse=True)[:4]
    subsets = dict(dev=[s for s in primary if oracle[s]['split'] == 'dev'],
                   reserve=[s for s in primary if oracle[s]['split'] == 'reserve'],
                   visible=visible, masked=masked,
                   longest4distinct=[s for s in primary if gaps[s] in longest])
    for side in (6, 10, 14):
        subsets['side'+str(side)] = [s for s in primary if sizes[s] == side]
    effects, costs, diagnostics, controls, contrasts = {}, {}, {}, {}, {}
    schema = ['source', 'arm', 'result_sha256', 'reads', 'hit_bits_in_query_order',
              'verified_remaining', 'verification_pixels', 'inflate_wall_ns', 'inflate_cpu_ns',
              'locator_wall_ns', 'locator_cpu_ns', 'worker_cpu_ns', 'worker_peak_kib',
              'spawn_call_ns', 'request_wall_ns', 'verification_wall_ns', 'verification_cpu_ns']
    trials = []
    for arm in ALL:
        arm_rows = [rows[s, arm] for s in primary]
        effects[arm] = dict(total=quality(arm_rows))
        for title, group in subsets.items():
            v = quality([rows[s, arm] for s in group])
            effects[arm][title] = [v['complete'], v['n'], v['single_post']]
        cells = [sum(compact(r), []) for r in arm_rows]
        trials.extend(cells)
        costs[arm] = {schema[i]: [min(col), median(col), max(col)]
                      for i, col in enumerate(zip(*cells)) if i in (3, 6) or i >= 7}
        def changed(fam, a, b, slot):
            def value(k):
                return [p['cue'] for p in rows[fam[k], arm]['result']['candidates'] if p['slot'] == slot]
            return bool(value(a) and value(b) and value(a) != value(b))
        contrasts[arm] = {
            'noise_same_proposals': sum(rows[f['noise'], arm]['result']['candidates'] ==
                                        rows[f['base0'], arm]['result']['candidates'] for f in families.values()),
            'three_route_cues_differ': sum(all(changed(f, a, b, 'route') for a, b in
                                        [('base0', 'base1'), ('base0', 'other'), ('base1', 'other')])
                                          for f in families.values()),
            'cut_contact_cues_differ': sum(changed(f, 'base'+j, 'cut'+j, 'contact_'+j)
                                           for f in families.values() for j in ('0', '1')),
            'cut_same_addresses': sum(addresses(rows[f['base'+j], arm]) == addresses(rows[f['cut'+j], arm])
                                      for f in families.values() for j in ('0', '1'))}
        comparator = 'basic' if arm in ('objects', 'hypotheses', 'joint') else 'combined'
        controls[arm] = dict(reference=comparator,
                             same_addresses=sum(addresses(rows[s, arm]) == addresses(rows[s, comparator])
                                                for s in primary),
                             same_decision=sum(rows[s, arm]['post'] == rows[s, comparator]['post']
                                               for s in primary))
        if arm not in SIX:
            continue
        diagnostics[arm] = {}
        for group in ('paired', 'boundary', 'mirror'):
            alt = [mirrors[s] if group == 'mirror' else links[s][group] for s in primary]
            reruns = [rows[t, arm] for t in alt]
            v = quality(reruns)
            v['digest'] = digest([compact(r)[0] for r in reruns])
            v['same_outcomes'] = sum(a['before'] == b['before'] and a['post'] == b['post']
                                     for a, b in zip(arm_rows, reruns))
            if group != 'mirror':
                v['same_projected'] = sum(normalized(rows[s, arm], meta[s]) == normalized(rows[t, arm], meta[t])
                                          for s, t in zip(primary, alt))
            diagnostics[arm][group] = v
    paired = {}
    for a, b in [('multiscale', 'basic'), ('combined', 'extent'), ('joint', 'basic'),
                 ('combined', 'minus_joint')]:
        delta = []
        for _, family in sorted(families.items()):
            ids = sorted(set(family.values()))
            x = [rows[s, a] for s in ids]
            y = [rows[s, b] for s in ids]
            delta.append([quality(x)['complete'] - quality(y)['complete'],
                          median(u['costs']['locate'][1]-v['costs']['locate'][1] for u, v in zip(x, y)),
                          median(u['costs']['request_wall_ns']-v['costs']['request_wall_ns'] for u, v in zip(x, y))])
        paired[a+'_'+b] = delta
    result = dict(effects=effects, contrasts=contrasts, controls=controls, diagnostics=diagnostics,
                  costs_min_median_max=costs, paired=paired, longest_seconds=[str(g) for g in longest],
                  deterministic_primary_sha256=digest([r[:7] for r in trials]),
                  code={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in HERE.glob('*.py') if p.stem in ('run', 'locator', 'verify')})
    (out/'summary.json').write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    with (out/'trials.jsonl').open('w') as fp:
        print(json.dumps(schema), file=fp)
        for row in trials:
            print(json.dumps(row, separators=(',', ':')), file=fp)


if __name__ == '__main__':
    main()
