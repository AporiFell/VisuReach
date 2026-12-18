"""Separate counterfactuals. Remove exactly one store, preserve each native answer."""
from pathlib import Path
import sys

from closure import Grant, digest, wire
from joint03 import joint
from run import stats, delta
from sources03 import MEDIA, PINS

ORDER = ('all', 'pixels', 'features', 'flows', 'tracks', 'roots')
TRACE = (('R0', 60, 72), ('R0', 60, 72), ('R0', 58, 83),
         ('R3', 60, 66), ('R4', 60, 66), ('R3', 60, 66), ('R4', 60, 66))


def arm(media, case, drop):
    stem = MEDIA[case]
    path = media / (stem + '.mp4')
    grant = Grant('shared03-store-study', PINS[stem], 1)
    rows = []
    with joint(path, grant, lambda g: g == grant, 'B') as (task, m):
        # Compare identical, already clocked and sealed sessions. Clear any scan
        # residency uniformly so only the measurements below populate the stores.
        task.shared.scan()
        for store in (task.shared.gray, task.shared.bgr):
            store.clear()
            store.peak = store.evictions = 0
        if drop == 'pixels':
            task.shared.gray.limit = task.shared.bgr.limit = 0
        elif drop in ('features', 'flows', 'tracks'):
            getattr(task.shared, drop).limit = 0
        state = task.state.task.task
        start = stats()
        for op, a, b in TRACE:
            before = stats()
            if drop == 'roots':
                state.state.clear()
                state.bytes = 0
            x = task.observe(op, task.pts[a], task.pts[b])
            assert x['status'] == 'COMPUTED' and x['evidence'] == 'NOT_OBSERVED'
            rows.append(dict(op=op, result=digest(x['data']), roots=x['accounting'],
                             cost=delta(before)))
        cost = delta(start)
        access = [r for r in m.events if r['kind'] == 'bounded']
        assert all(r['reject'] is None for r in access)
        return dict(case=case, drop=drop, cost=cost, steps=rows, seek_count=len(access),
                    decoded=sum(r['decoded'] for r in access), counters=task.shared.snapshot())


if __name__ == '__main__':
    control = None
    for mode in (*ORDER, *reversed(ORDER)):
        result = arm(Path(sys.argv[1]), sys.argv[2], mode)
        outcomes = [r['result'] for r in result['steps']]
        if control is None:
            control = outcomes
        assert outcomes == control
        print(wire(result).decode(), flush=True)
