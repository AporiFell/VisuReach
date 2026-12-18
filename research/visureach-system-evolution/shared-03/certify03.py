"""Offline gate. Keep individual hashes private, publish only whole-stream seals."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from closure import Grant, digest, wire
from media02 import bind_analysis
from sources03 import MEDIA, PINS
from run import stats, delta


def reference(src, name, pin, private):
    grant = Grant('s03-calibration-' + name, pin, 1)
    start = stats()
    with bind_analysis(src, grant, lambda g: g == grant, 'D') as (task, m):
        n = len(task.pts)
        probe = delta(start)
        hashes = bytearray()
        for bgr in task.index.raster_stream(src, task.shared.size, n):
            hashes.extend(sha256(bgr).digest())
        task.guard()
        assert len(hashes) == 32 * n
        record = dict(case=name, source=pin, frames=n, binding=task.binding,
                      keys=digest(m.key), bgr=sha256(hashes).hexdigest(),
                      time_base=task.meta['time_base'], analysis=task.shared.size)
        (private / (name + '.hashes')).write_bytes(hashes)
        (private / (name + '.clock')).write_bytes(m.raw)
        print(wire(dict(record, probe=probe, total=delta(start))).decode(), flush=True)


if __name__ == '__main__':
    for case in sys.argv[3:]:
        stem = MEDIA[case]
        reference(Path(sys.argv[1]) / (stem + '.mp4'), case, PINS[stem], Path(sys.argv[2]))
