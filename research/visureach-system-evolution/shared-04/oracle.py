"""Out-of-process regression only. Execute in the unmodified Shared-03 worktree."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from adaptive import seal
from bench03 import requests
from closure import digest, Grant, wire
from media02 import bind_analysis
from shared import clone

BASE = '78c402cb3aa24ed50a52065d89efbbeb21331202'


def check(path):
    pin = subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    assert pin == BASE
    grant = Grant('frozen-audit',seal(path),1)
    with bind_analysis(path,grant,lambda g: g == grant,'D') as (t, m):
        raw = t.index.raster_stream
        stream = sha256()
        def record(*args, **kwargs):
            for b in raw(*args, **kwargs):
                stream.update(sha256(b).digest())
                yield b
        # Observe the pinned sequential scan without enabling speculative reads.
        from types import SimpleNamespace
        t.shared.ix = SimpleNamespace(raster_stream=raw,
            low_level_scan=clone(t.index.low_level_scan, raster_stream=record))
        answers = []
        for op,i,j in requests(len(t.pts)):
            a = t.observe(op,t.pts[i],t.pts[j])
            assert a['status']=='COMPUTED' and a['outside']=='NOT_COMPUTED'
            answers.append([op,t.pts[i],t.pts[j],digest(a['data']),a['accounting']])
        return dict(base=pin, source=grant.source, frames=len(t.pts), clock=t.binding,
                    keys=digest(m.key), bgr=stream.hexdigest(), answers=answers)


if __name__ == '__main__':
    print(wire(check(Path(sys.argv[1]).resolve(strict=True))).decode())
