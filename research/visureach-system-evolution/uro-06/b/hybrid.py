"""URO-06 B: one private task; hot E witnesses, cold append log, compact references.
Requires the pinned URO-05 lifecycle and its exact URO-04/EW/Q6 execution scope.
"""
import inspect
import json
import os
import struct
import time
from collections import Counter, OrderedDict, defaultdict
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import lifecycle as u5

PIN = 'a4551f56f7b553c8716be2fc73f8cb7ac55bf81b44ec0a8bdb8965c50bf0cd22'
CHANNELS = (None, 'R0', 'R1', 'R3', 'R4', 'spatial', 'E')
REF = struct.Struct('<qQ32sB')  # negative offset = -(hot offset + 1)
PAGE = struct.Struct('<QQ32s')
WITNESSES = ('R3', 'R4')
MIB = 1 << 20


class Pages(u5.Pages):
    """Same native cursor contract; read only the requested records, verify each."""
    def __getitem__(self, slc):
        start, end, step = slc.indices(len(self))
        if step != 1 or end-start > 256:
            raise ValueError('expected native page request')
        obj = self.obj
        index = obj.index.get(self.channel, b'')
        if len(index) != len(self)*PAGE.size:
            raise OSError('incomplete channel index')
        out = []
        with obj.path.open('rb') as f:
            if os.fstat(f.fileno()).st_size != obj.stats['routes']['length']:
                raise OSError('routes size mismatch')
            for j in range(start, end):
                off, n, h = PAGE.unpack_from(index, j*PAGE.size)
                raw = u5.validate(os.pread(f.fileno(), n, off), h)
                out.append(json.loads(raw))
                obj.stats['page_bytes'] += len(raw)
        obj.stats['page_reads'] += 1
        return out


class Hybrid(u5.Disk):
    """Native write order, two logical endpoints, one physical proposal.
    Limits apply to logical buffers, not Python object overhead or total RSS.
    The cold log is disposable, not a recovery journal.
    """
    def __init__(self, folder, stats, cap, *, hot=112*MIB, block=MIB, pages=16, metadata=192*MIB):
        if any(type(v) != int or v < 0 for v in (cap, hot, pages, metadata, block)) or not block:
            raise ValueError('invalid storage limit')
        self.stats, self.cap = stats, cap
        self.hot_limit, self.block, self.pages, self.meta_limit = hot, block, pages, metadata
        stats.update(dict(hot_limit=hot, block=block, read_cache_pages=pages, meta_limit=metadata))
        self.dbfile = Path(folder)/'cold.bin'
        self.log = self.dbfile.open('x+b', buffering=MIB)
        self.written = self.flushed = self.meta = 0
        self.cache = OrderedDict()
        self.hot = bytearray()
        self.by_pts = defaultdict(dict)
        self.index = defaultdict(bytearray)
        self.seen = set()
        self.last = None
        self.count, self.totals = Counter(), Counter()
        self.domains = u5.Domains(self)
        self.evo = u5.Sequence(self, 'evo')
        self.witnesses = {}
        self.path = self.pending = None
        self.i = 0
        self.start = time.process_time(), time.perf_counter()

    def _reserve(self, n):
        if self.meta + n > self.meta_limit:
            raise MemoryError('hybrid index payload limit; no partial acceptance')
        self.meta += n
        self.stats['meta_peak_payload'] = max(self.stats['meta_peak_payload'], self.meta)

    def insert(self, t, p, b, c=None):
        if not isinstance(b, bytes) or not b:
            raise ValueError('expected immutable nonempty record')
        n = len(b)
        self._reserve(REF.size)
        s = self.stats
        if t == 'proposal' and c is None:
            # Pinned Disk.item sends this same immutable bytes object twice,
            # in immediate succession: first with a channel, then without.
            if self.last is None or b is not self.last[0] or p <= self.last[1]:
                raise ValueError('unexpected proposal order')
            _, _, off, h = self.last
            self.last = None
            s['proposal_aliases'] += 1
            s['proposal_alias_bytes'] += n
        else:
            if self.last is not None:
                raise ValueError('missing second endpoint')
            h = sha256(b).digest()
            if t in WITNESSES and len(self.hot) + n <= self.hot_limit:
                off = -len(self.hot) - 1
                self.hot.extend(b)
                s['hot_peak_payload'] = len(self.hot)
            else:
                off = self.written
                if self.log.write(b) != n:
                    raise OSError('short cold write')
                self.written += n
                s[t+'_cold_written'] += n
            if t == 'proposal':
                self.last = b, p, off, h
        self.by_pts[t].setdefault(p, bytearray()).extend(REF.pack(off, n, h, CHANNELS.index(c)))
        s[t+'_stored_bytes'] += n
        s['max_record'] = max(s['max_record'], n)

    def flush(self):
        if self.flushed != self.written:
            self.log.flush()
            # Previously cached final partial block may have grown.
            self.cache.pop(self.flushed // self.block, None)
            self.flushed = self.written

    def _cold(self, off, n):
        if off+n > self.flushed:
            self.flush()
        s = self.stats
        s['cold_requested'] += n
        j, k = divmod(off, self.block)
        if not self.pages or k+n > self.block:
            data = os.pread(self.log.fileno(), n, off)
            s['direct_reads'] += 1
            s['log_pread_bytes'] += len(data)
            return data
        data = self.cache.get(j)
        if data is None:
            if len(self.cache) == self.pages:
                self.cache.popitem(last=False)
            data = os.pread(self.log.fileno(), self.block, j*self.block)
            self.cache[j] = data
            s['block_reads'] += 1
            s['log_pread_bytes'] += len(data)
            s['read_cache_peak_blocks'] = max(s['read_cache_peak_blocks'], len(self.cache))
        else:
            self.cache.move_to_end(j)
            s['block_hits'] += 1
        return data[k:k+n]

    def keys(self, t):
        return iter(self.by_pts[t])  # dictionary order is first insertion, not sorted PTS

    def read(self, t, p):
        for off, n, h, c in REF.iter_unpack(self.by_pts[t].get(p, b'')):
            if off < 0:
                raw = self.hot[-off-1:-off-1+n]
                self.stats['hot_read_bytes'] += len(raw)
            else:
                raw = self._cold(off, n)
            self.stats[t+'_read_bytes'] += len(raw)
            yield u5.validate(raw, h), CHANNELS[c]

    def __contains__(self, key):
        return u5.encode(key) in self.seen

    def add(self, key):
        raw = u5.encode(key)
        if raw in self.seen:
            raise ValueError('duplicate key')
        self._reserve(len(raw))
        self.seen.add(raw)

    def append_route(self, write, raw, channel):
        if channel is not None:
            self._reserve(PAGE.size)
            self.index[channel].extend(PAGE.pack(write.logical, len(raw), sha256(raw).digest()))
            self.count[channel] += 1
        write(raw)

    # Preserve pinned document construction, field order and final count checks.
    _src = inspect.getsource(u5.Disk.publish)
    if _src.count('self.db.commit()') != 1:
        raise RuntimeError('unexpected lifecycle')
    publish = u5.construct(u5.Disk.publish, _src.replace('self.db.commit()', 'self.flush()'))

    def _retire(self, names):
        for name in names:
            blocks = self.by_pts.pop(name, {})
            self.meta -= sum(map(len, blocks.values()))

    def stop(self, stage):
        if self.last is not None:
            raise ValueError('proposal missing second endpoint')
        self.flush()
        if stage == 'join':
            # Both global E joins returned; chain sequences remain separately.
            if any(w.kept != w.retired or not w.closed for w in self.witnesses.values()):
                raise RuntimeError('incomplete witness frontier')
            self._retire(WITNESSES)
            self.hot.clear()
        if stage == 'evo_routes':
            self.meta -= sum(map(len, self.seen))
            self.seen.clear()
        if stage == 'publish_routes':
            self._retire(('proposal', 'spatial', 'evo'))
        if stage == 'finish_gzip':
            self._retire(tuple(self.by_pts))
            self.cache.clear()
            self.stats['live_route_index_payload'] = self.meta
            if self.meta != sum(map(len, self.index.values())):
                raise RuntimeError('reference accounting mismatch')
            # Only the routes file and compact page index have future readers.
            self.log.close()
        super().stop(stage)
        if stage == 'finish_gzip':
            self.stats['db_bytes'] = self.dbfile.stat().st_size
            self.dbfile.unlink()

    def close(self):
        try:
            if getattr(self, 'f', None) and not self.f.closed:
                self.f.close()
        finally:
            self.log.close()
            if self.dbfile.exists():
                self.stats['db_bytes'] = self.dbfile.stat().st_size
            self.hot.clear()
            self.cache.clear()
            self.by_pts.clear()
            self.index.clear()
            self.seen.clear()
            self.last = None


@contextmanager
def activate(*, cap=2*MIB, rasters=48, **limits):
    """Single fresh isolated worker, same authorization as URO-05; no cross-task reuse."""
    import paged, measurements
    if sha256(Path(u5.__file__).read_bytes()).hexdigest() != PIN:
        raise ValueError('unpinned lifecycle')
    if type(rasters) != int or rasters < 1:
        raise ValueError('expected positive raster cache size')
    class Cache(paged.Pages):
        def __init__(self, spool, capacity, stats, progress):
            super().__init__(spool, rasters, stats, progress)
    def store(folder, stats, cap):
        return Hybrid(folder, stats, cap, **limits)
    with measurements.external_lock, patch.object(u5, 'Disk', store), patch.object(u5, 'Pages', Pages), \
            patch.object(paged, 'Pages', Cache), u5.activate(cap=cap) as stats:
        stats['raster_capacity'] = rasters
        yield stats
