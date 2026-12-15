"""Equal-support experiment. Label access is deliberately isolated from selection."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time

import numpy as np

from . import nominate
from .collect import aks_l, apollo, fixture, PHOTO
from . import bunny
import selector

EW_PIN = '323df669bb806984e18c25b3a75756504d646491'


class Bound(dict):
    """Only for authenticated local replay of a single collection."""


def metrics(rows, labels, pts, hz, ids, k):
    for picks in rows.values():
        if len(set(picks)) != len(picks) or len(picks) > k or not set(picks) <= set(ids):
            raise ValueError('budget or support mismatch')
    counts = [sum(a <= i < b for i in rows[q]) for a, b, q in labels]
    short = [n for n, (a, b, _) in zip(counts, labels) if (pts[b-1]-pts[a])/hz <= 2]
    total = sum(len(rows[q]) for q in {q for _, _, q in labels})
    hits = sum(n > 0 for n in counts)
    distances = [min((max(pts[a]-pts[i], pts[i]-pts[b-1], 0)/hz for i in rows[q]), default=None)
                 for a, b, q in labels]
    return dict(picks=rows, event_recall=[hits, len(labels)], short_recall=[sum(n > 0 for n in short), len(short)],
                repeated=[sum(counts)-hits, total], in_bracket=[sum(counts), total],
                mean_nearest_s=None if None in distances else round(sum(distances)/len(distances), 4),
                used=sum(map(len, rows.values())), budget=k*len(rows))


def timed(fn):
    ws, cs = [], []
    for _ in range(11):
        t, c = time.perf_counter_ns(), time.process_time_ns()
        out = fn()
        ws.append(time.perf_counter_ns()-t)
        cs.append(time.process_time_ns()-c)
    return out, dict(wall_us=median(ws)/1000, cpu_us=median(cs)/1000)


def amr(ew, field, binding, k, radius):
    """EW AMR is a scope expander, not a ranker. Use half the budget for distinct
    QCSF seeds, then round-robin highest remaining measured cosine in each scope.
    """
    samples = field['samples']
    out = {}
    for q in field['distributions']:
        order = sorted(samples, key=lambda s: s['matches'][q]['rank'])
        seeds, scopes = [], []
        for s in order:
            p = s['pts']
            if all(abs(p-other) > radius for other in seeds):
                seeds.append(p)
                span = ew.refine_amr_scope('', (p-radius, p+radius), source_binding=binding)
                if span['automatic_attachments'] or span['source_sha256'] != binding[0]['sha256']:
                    raise ValueError('AMR binding')
                scopes.append(set(span['candidate_pts']))
                if len(seeds) == (k+1)//2:
                    break
        chosen = []
        while len(chosen) < k:
            old = len(chosen)
            for scope in scopes:
                pick = next((s['ordinal'] for s in order
                             if s['pts'] in scope and s['ordinal'] not in chosen), None)
                if pick is not None:
                    chosen.append(pick)
                if len(chosen) == k:
                    break
            if old == len(chosen):
                break
        out[q] = (chosen + [s['ordinal'] for s in order if s['ordinal'] not in chosen])[:k]
    return out


def upstream(root, ids, field, k, depth):
    with tempfile.TemporaryDirectory() as d:
        frames, scores = Path(d)/'frames.json', Path(d)/'scores.json'
        qs = list(field['distributions'])
        frames.write_text(json.dumps([ids]*len(qs)))
        scores.write_text(json.dumps([[s['matches'][q]['cosine'] for s in field['samples']] for q in qs]))
        rows, cost = selector.select(root, scores, frames, count=k, model='clip', depth=depth)
        return dict(zip(qs, rows, strict=True)), cost


def run(path, root, ew, k):
    data = json.loads(path.read_text())
    f, r, req, pts = (data[key] for key in ('field', 'result', 'request', 'pts'))
    ids = [s['ordinal'] for s in f['samples']]
    queries = [q['id'] for q in req['queries']]
    hz = req['time_base'][1]
    vec_file = path.with_suffix('.npy')
    v = Bound(zip(ids, np.load(vec_file, allow_pickle=False), strict=True))
    v.request_sha256, v.scorer_sha256 = f['request_sha256'], f['scorer_sha256']
    if (aks_l.digest(f) != r['field_sha256'] or v.request_sha256 != aks_l.digest(req)
            or v.scorer_sha256 != aks_l.digest(r['scorer']) or k > req['budget']['per_query']
            or any(pts[s['ordinal']] != s['pts'] for s in f['samples'])):
        raise ValueError('bad replay')
    # Replay the actual incumbent from measured rows. No model in the timed portion.
    by_id = {s['ordinal']: [s['matches'][q]['cosine'] for q in queries] for s in f['samples']}

    class Replay:
        request_sha256 = v.request_sha256
        identity = r['scorer']
        timeline = aks_l.Timeline(req['sha256'], req['stream'], tuple(req['time_base']),
                                  tuple(pts), tuple(r['native_frame_xywh'][2:]))

        def scores(self, indices):
            return [by_id[i] for i in indices]

        def finish(self):
            pass

    (again, replay), cost = timed(lambda: aks_l.locate(req, Replay()))
    if replay != f or again != r:
        raise ValueError('incumbent replay differs')
    incumbent = {q: [z['ordinal'] for z in again['candidates'] if z['query'] == q][:k] for q in queries}
    arms = {'qcsf1': (incumbent, cost)}
    binding = (dict(sha256=req['sha256'], time_base=f'1/{hz}'), [dict(pts=p) for p in pts])
    arms['ew_scope_rank'] = timed(lambda: amr(ew, f, binding, k, req['budget']['radius_pts']))
    for mode in ('topk', 'time', 'adjacent', 'event', 'fusion'):
        proposals, cost = timed(lambda: nominate(f, v, k, mode))
        arms[mode] = ({q: [z['ordinal'] for z in proposals[q]] for q in queries}, cost)
    arms['aks_default'] = upstream(root, ids, f, k, None)
    if k == 4:
        arms['aks_depth2'] = upstream(root, ids, f, k, 2)
    labels = {
        PHOTO: fixture.SHOTS, apollo.SOURCE: [(a, b, q) for q, (a, b, _) in apollo.BRACKETS.items()],
        bunny.SOURCE: bunny.LABELS,
    }[req['sha256']]
    measured = sum(any(a <= i < b for i in ids) for a, b, _ in labels)
    output = {}
    for name, (rows, cost) in arms.items():
        if set(rows) != set(queries):
            raise ValueError('incomplete query rows')
        output[name] = dict(cost=cost, **metrics(rows, labels, pts, hz, ids, k))
    return dict(source=req['sha256'], sample_count=len(ids), support_sha256=aks_l.digest(ids),
                request_sha256=v.request_sha256, field_sha256=r['field_sha256'],
                feature_file_sha256=selector.digest(vec_file), labels_supported=measured,
                feature_collection=data['cost'], arms=output)


def main(aks, ew_path, scratch, dest):
    if subprocess.check_output(['git', '-C', ew_path, 'rev-parse', 'HEAD'], text=True).strip() != EW_PIN:
        raise ValueError('wrong EvidenWeft revision')
    subprocess.run(['git', '-C', ew_path, 'diff', '--exit-code', 'HEAD', '--', 'evidenweft_runtime', 'p1'],
                   check=True)
    sys.path.insert(0, str(ew_path.resolve()))
    import evidenweft_runtime as ew
    if Path(ew.__file__).resolve().parent.parent != ew_path.resolve():
        raise ValueError('unexpected EW runtime')
    out = dict(aks=selector.PIN, ew=EW_PIN, cases={})
    for name in ('controlled128', 'controlled96+32', 'controlled256', 'apollo124', 'bunny298'):
        for k in (4, 3):
            key = f'{name}@{k}'
            out['cases'][key] = run(scratch/(name+'.json'), aks, ew, k)
            print(key, {arm: row['event_recall'][0] for arm, row in out['cases'][key]['arms'].items()})
    dest.write_text(json.dumps(out, sort_keys=True, separators=(',', ':')) + '\n')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
