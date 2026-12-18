"""External, one-request-at-a-time replay with a fresh D1 worker for every cell."""
import argparse
import os
from pathlib import Path
import random
import sys
import tempfile

import bench02 as old
from closure import Grant, digest
from media02 import bind_analysis, proof_bound
from planner import require
from retention02 import configure
from run import decode_meter, delta, stats
from telemetry02 import timeline
from sources03 import MEDIA, PINS

out = old.out


def requests(n):
    for k, q in enumerate(old.rounds_for(n), 1):
        if k > 7:
            break
        yield q
    yield 'R0', n // 2, n // 2 + 13
    for seed in (19202, 31903):
        i = random.Random(seed).randrange(n // 3, 2 * n // 3)
        yield 'R0', i, i + 13
        if seed == 19202:
            yield 'R0', i, i + 13
    yield 'R0', n - 23, n - 10


def worker(a):
    mode = a.lanes
    name = MEDIA[a.case]
    src = (a.media / (name + '.mp4')).resolve(strict=True)
    grant = Grant('shared-03-' + a.case, PINS[name], 1)
    events = []
    if mode in ('A', 'C'):
        manager = bind_analysis(src, grant, lambda g: g == grant, 'D')
    else:
        from joint03 import joint
        manager = joint(src, grant, lambda g: g == grant, mode)
    begin = stats()
    with tempfile.TemporaryDirectory() as d:
        meter, decode, logs = decode_meter(Path(d), src)
        with timeline(events), meter, manager as (task, media):
            if mode in ('A', 'C'):
                configure(task, 'stock' if mode == 'A' else 'band')
            out(kind='prepare', binding=task.binding, frames=len(task.pts), case=a.case,
                profile=mode, source=task.meta['sha256'], cost=delta(begin),
                native_probe=task.probe, decode=decode(), retention=task.shared.snapshot(),
                affinity=sorted(os.sched_getaffinity(0)))
            for k, (op, i, j) in enumerate(requests(len(task.pts)), 1):
                st = stats()
                first = len(logs)
                at = task.pts[i], task.pts[j]
                reply = task.observe(op, *at)
                data = reply.pop('data')
                require(reply['status'] == 'COMPUTED', 'tool unavailable')
                rows = len(data) if op not in ('amr', 'dacf') else len(
                    data['candidate_pts' if op == 'amr' else 'edges'])
                result = digest(data)
                del data
                out(kind='round', k=k, query=[op, *at], result=result, data_rows=rows,
                    receipt=reply, retention=task.shared.snapshot(), decode=decode(first),
                    cost=delta(st), cumulative=delta(begin))
                if k == 1:
                    st = stats()
                    proof = proof_bound(src, task, media)
                    out(kind='proof', k=k, proof=proof, cost=delta(st), cumulative=delta(begin))
            index = media.events
        out(kind='done', cost=delta(begin), analysis=decode(), operations=events, index=index)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('media', type=Path)
    parser.add_argument('case', choices=MEDIA)
    parser.add_argument('lanes')
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--rounds', type=int, choices=[12], default=12)
    parser.add_argument('--limit', type=int, default=540)
    a = parser.parse_args()
    if a.worker:
        secondary = os.environ.get('S03_SECONDARY') == '1' or a.case != '644'
        os.sched_setaffinity(0, {5, 6, 7, 8} if secondary else {1, 2, 3, 4})
        worker(a)
        return
    old.prior.__file__ = __file__
    a.no_screen = a.no_proof = False
    os.sched_setaffinity(0, {0})
    for lane in a.lanes.split(','):
        require(lane in tuple('ABCDEFG'), 'unknown profile')
        row = old.prior.supervise(a, lane)
        require(row['status'] == 'complete', 'worker incomplete')
        out(**row)
        print(a.case, lane, round(row['sampled']['wall'], 2), file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
