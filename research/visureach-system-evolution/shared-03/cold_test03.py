"""Independent, pre-DACF middle query plus the exact historical eight-second fault."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

import access03 as a
from closure import Grant, digest, wire
from joint03 import joint
from run import stats, delta
from sources03 import MEDIA, PINS


def run(root, private):
    name = MEDIA['644']
    src = root / (name + '.mp4')
    grant = Grant('s03-first-middle', PINS[name], 1)
    start = stats()
    with joint(src, grant, lambda g: g == grant, 'B', reference_dir=private) as (task, m):
        setup = delta(start)
        j = len(task.pts)//2
        first = stats()
        result = task.observe('R0', task.pts[j], task.pts[j+13])
        elapsed = delta(first)
        assert task.shared.cached_scan is None and m.events[-1]['kind'] == 'bounded'
        assert m.events[-1]['reject'] is None and result['evidence'] == 'NOT_OBSERVED'
        # Same integer addresses and exact hint as the 39 s failure in Shared-02.
        ids = list(range(61, 67))
        plan = a.windows(m, ids)
        origin, _, rows, group = plan[0]
        hint = Fraction(8) / Fraction(m.meta['time_base'])
        assert hint.denominator == 1
        with patch.object(a, 'windows', return_value=[(origin, int(hint), rows, group)]):
            before = stats()
            stream = task.shared.ix.raster_stream(src, task.shared.size, len(ids), ordinals=ids)
            actual = sha256(b''.join(bytes(b) for b in stream)).hexdigest()
            negative = delta(before)
        prior = Path(__file__).resolve().parent.parent/'shared-02/results/seek644.jsonl'
        baseline = json.loads(prior.read_text().splitlines()[-1])
        assert m.events[-2]['reject'] and m.events[-1]['kind'] == 'walk'
        assert actual == baseline['raster_seal']
        print(wire(dict(case='644', setup=setup, first=elapsed, result=digest(result['data']),
                        accounting=result['accounting'], bad_hint_seconds=8, fault_with_walk=negative,
                        walk_seal=actual, events=m.events)).decode())


if __name__ == '__main__':
    run(*map(Path, sys.argv[1:]))
