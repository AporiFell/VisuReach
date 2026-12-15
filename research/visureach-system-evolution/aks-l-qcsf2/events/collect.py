"""Collect pinned QCSF-1 fields once. Never distribute the derived embeddings."""
from pathlib import Path
import json
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'aks-l-qcsf'))
import aks_clip
import aks_l
import apollo
import fixture

PHOTO = '923c74202209ac9d0db93bc554c670f3c0d898d1eb1694ba1754b2d8b9172045'


class Tap(aks_clip.Clip):
    def scores(self, indices):
        import torch
        rows = []

        def record(module, inputs, output):
            rows.extend(torch.nn.functional.normalize(output).cpu().numpy().copy())

        handle = self.model.visual_projection.register_forward_hook(record)
        try:
            scores = super().scores(indices)
        finally:
            handle.remove()
        self.vectors.update(zip(indices, rows, strict=True))
        return scores


def collect(weights, photo, movie, scratch):
    scratch.mkdir()
    for case, path, broad, local in [
        ('controlled128', photo, 128, 0), ('controlled96+32', photo, 96, 32),
        ('controlled256', photo, 256, 0), ('apollo124', movie, 124, 0),
    ]:
        natural = case.startswith('apollo')
        hz = 2997 if natural else 1000
        req = dict(sha256=apollo.SOURCE if natural else PHOTO, stream=0,
                   time_base=[1, hz], span=[0, 360100 if natural else 128000],
                   queries=apollo.QUERIES if natural else fixture.QUERIES, low_below=.2,
                   budget=dict(broad=broad, local=local, pairs=(broad+local)*4,
                               per_query=4, radius_pts=2*hz))
        t, c = time.perf_counter(), time.process_time()
        plug = Tap(path, req, weights)
        plug.vectors = {}
        result, field = aks_l.locate(req, plug)
        cost = dict(wall_s=time.perf_counter()-t, cpu_s=time.process_time()-c, **plug.stats)
        ids = [s['ordinal'] for s in field['samples']]
        np.save(scratch / (case + '.npy'), np.stack([plug.vectors[i] for i in ids]))
        (scratch / (case + '.json')).write_text(json.dumps(dict(
            request=req, result=result, field=field, pts=plug.timeline.pts, cost=cost)))
        del plug
        print(case, len(ids), cost, flush=True)


if __name__ == '__main__':
    collect(*map(Path, sys.argv[1:]))
