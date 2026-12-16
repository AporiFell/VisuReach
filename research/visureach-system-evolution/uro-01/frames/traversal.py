"""Isolated research transport for a committed, serial Q6 discovery batch.

No changes to the installed trees, selector, relationship plan or evidence path.
Use in a fresh worker. No parallel jobs: EW itself mutates module bindings.
"""
from collections import Counter, defaultdict
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
Q6 = HERE.parents[1] / 'aks-l-qcsf6'
sys.path.insert(0, str(Q6))
from checkpoint import Checkpoint, trace, stamp, source_digest, require
from measurements import external_lock


class Gray:
    """Module-local observer for the two exact COLOR_BGR2GRAY call sites."""
    def __init__(self, owner, lane):
        self.owner, self.lane = owner, lane

    def __getattr__(self, name):
        return getattr(cv2, name)

    def cvtColor(self, a, code, *args, **kwargs):
        o = self.owner
        if code != cv2.COLOR_BGR2GRAY or args or kwargs:
            return cv2.cvtColor(a, code, *args, **kwargs)
        idx = o.counts[self.lane + '_gray']
        # Reuse only on the very same immutable BGR array in this grant.
        if self.lane == 'relations' and idx < len(o.gray) and a is o.bgr[idx]:
            g = o.gray[idx]
            o.counts['gray_reused'] += 1
        else:
            g = cv2.cvtColor(a, code)
            o.counts['gray_computed'] += 1
            if self.lane == 'dacf' and o.active:
                require(a is o.bgr[idx] and len(o.gray) == idx, 'unaligned gray')
                g.setflags(write=False)
                o.gray.append(g)
        o.record(self.lane + '_gray', g)
        return g


class Traversal:
    """Explicit request plan, not a request to invoke additional algorithms.

    'share': exact EW clock + BGR/gray. 'split': additionally try a single
    source pass producing legacy RGB24 and global EW BGR24 separately.
    """
    def __init__(self, cp, mode='share', cap=64 << 20):
        require(mode in ('stock', 'share', 'split') and cp.active and cp.measures is not None
                and cp.measures.reuse and not cp.replacements and not cp.parallel_safe,
                'expected an isolated Q6 measurement grant')
        self.cp, self.mode, self.cap = cp, mode, cap
        self.m = cp.measures
        self.counts, self.hashes = Counter(), defaultdict(sha256)
        self.clock = self.file = None
        self.bgr, self.gray = [], []
        self.active = False

    def record(self, lane, array):
        self.hashes[lane].update(array)
        self.counts[lane] += 1

    def check(self, path):
        require(Path(path).resolve(strict=True) == self.cp.path
                and stamp(self.cp.path) == self.cp.identity and self.cp.active and not self.cp.revoked,
                'source changed')

    def probe(self, path):
        self.check(path)
        if self.clock is None or self.mode == 'stock':
            s, rows = self.orig_probe(path)
            self.counts['ew_clock_probes'] += 1
            require(s['sha256'] == self.m.sha, 'revision')
            self.clock = s, rows
            self.size = (320, max(8, round(320*s['height']/s['width'])))
            self.n = len(rows)
            self.payload = self.n * self.size[0] * self.size[1] * 4
            if self.active and self.payload > self.cap:
                self.active = False
                self.counts['color_budget_fallback'] += 1
        else:
            # Preserve every source hash read of the replaced EW probe.
            require(source_digest(Path(path)) == self.m.sha, 'source digest')
            self.counts['ew_clock_reused'] += 1
        self.check(path)
        return self.clock

    def decoder(self, argv, **kwargs):
        # The legacy path keeps its index-specific PNG checkpoints, window
        # formation, cleanup, independent descriptor and all error handling.
        self.counts['analysis_decoders'] += 1
        if self.mode != 'split' or not self.active:
            return self.orig_popen(argv, **kwargs)
        self.check(argv[argv.index('-i')+1])
        w,h = self.size
        script = Path(argv[argv.index('-/filter:v')+1]).read_text()
        from v05.engine import select_expression
        select = "select='" + select_expression(list(range(self.n))) + "'"
        require(script == f'{select},scale={w}:{h},format=rgb24', 'not complete source')
        self.file = self.m.folder/'dual-output.bgr'
        args = ['ffmpeg', '-nostdin', '-n', '-v', 'error', '-xerror', '-threads', '1',
                '-filter_complex_threads', '1', '-noautorotate', '-i', str(self.cp.path),
                '-filter_complex', f'[0:v:0]split=2[r][b];[r]{script}[rgb];'
                f'[b]scale={w}:{h},format=bgr24[bgr]',
                '-map', '[rgb]', '-fps_mode', 'passthrough', '-f', 'rawvideo', 'pipe:1',
                '-map', '[bgr]', '-fps_mode', 'passthrough', '-f', 'rawvideo', str(self.file)]
        self.counts['dual_passes'] += 1
        return self.orig_popen(args, **kwargs)

    def sequence(self, frames):
        result = self.orig_sequence(frames)
        for row in result:
            require(row['source_frame'] == self.counts['index_bgr'], 'partial index')
            self.record('index_bgr', row['rgb'])
            self.record('index_gray', row['gray'])
        return result

    def rasters(self, lane, path, size, n):
        self.check(path)
        require(self.size == size and n == self.n, 'different support')
        if self.active and self.triple and lane == 'relations':
            require(len(self.bgr) == len(self.gray) == n and self.finished, 'incomplete shared stream')
            feed = self.bgr
            self.counts['bgr_reused'] += n
        elif self.active and self.file is not None:
            w,h = size
            require(self.file.stat().st_size == w*h*3*n, 'incomplete BGR side')
            self.counts['spool_bytes'] += self.file.stat().st_size
            feed = np.memmap(self.file, dtype=np.uint8, mode='r', shape=(n,h,w,3))
        else:
            self.counts['analysis_decoders'] += 1
            feed = self.orig_stream(path, size, n)
        for frame in feed:
            if self.active and lane == 'dacf':
                frame.setflags(write=False)
                self.bgr.append(frame)
            self.record(lane+'_bgr', frame)
            yield frame
        self.check(path)
        if lane == 'dacf':
            self.finished = True

    def invoke(self, req):
        with external_lock:
            self.m._bind()
            import evidenweft_runtime.indexing as ix
            import evidenweft_runtime.relations as rel
            ix._attach_runtime_paths(self.m.runtime)
            import resumable
            require(Path(resumable.__file__).resolve().is_relative_to(self.m.runtime), 'wrong scanner')
            self.orig_probe = ix.probe_source
            self.orig_stream = ix.raster_stream
            self.orig_popen, self.orig_sequence = resumable.Popen, resumable.sequence
            require(self.orig_stream is rel.raster_stream and
                    self.m.ew.probe_source is rel.probe_source is self.orig_probe, 'different readers')
            # Replace module-local dependencies only during this locked call.
            with ExitStack() as stack:
                for module in (ix, self.m.ew, rel):
                    stack.enter_context(patch.object(module, 'probe_source', self.probe))
                for module, lane in ((ix, 'dacf'), (rel, 'relations')):
                    stack.enter_context(patch.object(module, 'raster_stream',
                                       lambda *a, lane=lane: self.rasters(lane, *a)))
                    stack.enter_context(patch.object(module, 'cv2', Gray(self, lane)))
                stack.enter_context(patch.object(resumable, 'Popen', self.decoder))
                stack.enter_context(patch.object(resumable, 'sequence', self.sequence))
                return self.m.run(req)

    def run(self, actions, **options):
        # One group already selected by the caller; no look-ahead to future
        # rounds. The Q6 host still admits, authorizes and charges each call.
        names = tuple(c['algorithm'] for c in actions[0]['calls'])
        require(names in (('full','dacf','relations'), ('full','relations'), ('dacf',), ('relations',), ('full',))
                and set(names) == self.cp.selected and not actions[0].get('parallel')
                and not any('calls' in a for a in actions[1:]), 'unsupported trace')
        self.triple = len(names) == 3
        self.active = self.mode != 'stock' and (self.triple or
                      (self.mode == 'split' and names == ('full','relations')))
        self.finished = False
        try:
            self.cp.ops.update({n:self.invoke for n in names})
            return self.cp.run('Joint live measurements; verify only explicit originals.',
                               trace(actions), mode='regression', **options)
        finally:
            self.gray.clear()
            self.bgr.clear()
            self.clock = None
            if self.file is not None:
                self.file.unlink(missing_ok=True)
