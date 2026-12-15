"""Sparse interior positives only; frozen before CLIP inference, no true duration claims."""
from pathlib import Path
import sys
import time
import json

import numpy as np

from .collect import Tap, aks_l

SOURCE = 'f78f39603e6774907f2faafabf26a667f4a6fc31769ec304a8a8f7c62d280508'
# Independently inspected thumbnails, ordinal = 48 * tick. Inclusive sampled tick runs.
TARGETS = {
    'bird': ('a purple bird against a blue sky', [(8, 10), (191, 195), (295, 297)]),
    'butterfly': ('a pink or purple butterfly', [(38, 40), (53, 55), (68, 70),
                                                    (93, 94), (237, 238)]),
    'apple': ('a big rabbit holding a red apple', [(44, 44), (46, 48)]),
    'group': ('three small cartoon animals together at the base of a tree',
              [(76, 77), (81, 84), (91, 92)]),
}
LABELS = [(48*a, 48*b+1, q) for q, (_, runs) in TARGETS.items() for a, b in runs]
QUERIES = [dict(id=q, object=q, hypothesis=q, text=text) for q, (text, _) in TARGETS.items()]


def collect(weights, path, scratch):
    req = dict(sha256=SOURCE, stream=0, time_base=[1, 24], span=[0, 14304],
               queries=QUERIES, low_below=.2,
               budget=dict(broad=298, local=0, pairs=1192, per_query=4, radius_pts=48))
    t, c = time.perf_counter(), time.process_time()
    plug = Tap(path, req, weights)
    plug.vectors = {}
    result, field = aks_l.locate(req, plug)
    cost = dict(wall_s=time.perf_counter()-t, cpu_s=time.process_time()-c, **plug.stats)
    ids = [s['ordinal'] for s in field['samples']]
    if ids != list(range(0, 14304, 48)):
        raise ValueError('unexpected sample support')
    np.save(scratch / 'bunny298.npy', np.stack([plug.vectors[i] for i in ids]))
    (scratch / 'bunny298.json').write_text(json.dumps(dict(
        request=req, result=result, field=field, pts=plug.timeline.pts, cost=cost)))
    print(cost, flush=True)


if __name__ == '__main__':
    collect(*map(Path, sys.argv[1:]))
