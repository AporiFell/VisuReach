"""Task-local D1 adapter. Neither the EW kernel nor the original tool reads a seek cache."""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch

import session
from access03 import Reader
from media02 import Media
from planner import require
from retention02 import configure
from shared import clone


def connect(task, media, hashes, cold):
    shared = task.shared
    original = task.index.raster_stream
    reader = Reader(media, shared.size, original, cold or hashes)

    def seal_scan(path, size, count):
        require(not hashes and path == media.path and size == shared.size and
                count == len(task.pts), 'foreign DACF stream')
        for bgr in original(path, size, count):
            hashes.append(sha256(bgr).digest())
            yield bgr
        require(len(hashes) == count, 'incomplete seal stream')
        reader.hashes = hashes
        cold.clear()
        media.events.append(dict(kind='seals', frames=count,
                                 bgr=sha256(b''.join(hashes)).hexdigest()))

    shared.ix = SimpleNamespace(raster_stream=reader.read, low_level_scan=clone(
        task.index.low_level_scan, raster_stream=seal_scan))


@contextmanager
def joint(path, grant, authorize, mode='B', *, retain_mib=96, reference_dir=None):
    require(mode in tuple('BDEFG'), 'unknown shared preparation mode')
    hashes = []
    with ExitStack() as stack:
        if mode in ('F', 'G'):
            from fused03 import Fused
            m = Fused(path, grant, authorize, hashes, 0 if mode == 'F' else retain_mib)
        else:
            m = Media(path, grant, authorize)
        stack.callback(m.close)
        stack.callback(hashes.clear)
        with patch.object(session, 'ClockLease', m.attach):
            task = stack.enter_context(session.session(path, grant, authorize, 'D'))
        require(task.clock == m.clock and task.meta == m.meta, 'clock drift')
        configure(task, 'band' if mode == 'D' else 'stock')
        cold = []
        if reference_dir is not None and mode in ('B', 'D'):
            from cold03 import load_reference
            cold = load_reference(task, m, reference_dir)
            stack.callback(cold.clear)
        connect(task, m, hashes, cold)
        if mode in ('F', 'G') and m.scan is not None:
            task.shared.cached_scan = m.scan
            task.shared.count['scan_frames'] = len(hashes)
            if m.gray.limit:
                task.shared.gray = m.gray
        elif mode in ('E', 'F', 'G'):
            task.shared.scan()
        task.guard()
        yield task, m
