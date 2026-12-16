"""URO-06 C: write closed PTS groups into the final route stream once.

Run only inside the isolated URO-05 whole-input harness. The placement of
the global join is intentional: finalizing an output group does NOT retire
measurement history, infer a negative observation, or create evidence.
"""
from collections import OrderedDict
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import time
from unittest.mock import patch

import lifecycle as life

LOCK = 'a4551f56f7b553c8716be2fc73f8cb7ac55bf81b44ec0a8bdb8965c50bf0cd22'
REWRITE = life.replace_rel


def rewrite(src, disk, mode, change):
    src = REWRITE(src, disk, mode, change)
    # Reuse the literal header of the pinned source, then verify it at publish.
    header = src.split('    routes_doc = ', 1)[1].split('    disk.stop("evo_routes")', 1)[0].strip()
    src = change(src, '    pages.plan(by_pair)',
                 '    disk.open_routes(' + header + ',clock)\n    pages.plan(by_pair)')
    src = change(src, '        pages.mark(i, j, clock, cache)',
                 '''        pages.mark(i, j, clock, cache)
        disk.complete_pair(i,j,pages.remaining)''')
    src = change(src, "    disk.stop('pairs_and_spill')",
                 "    disk.start_spatial(pages.remaining)\n    disk.stop('pairs_and_spill')")
    src = change(src, '            study = SpatialStudy(fs)',
                 '            disk.window(fs)\n            study = SpatialStudy(fs)')
    src = change(src, '            pages.spatial()', '            disk.end_window()\n            pages.spatial()')
    return change(src, "    disk.stop('spatial_and_spill')",
                  "    disk.start_evolution()\n    disk.stop('spatial_and_spill')")


class EvolutionSink:
    def __init__(self, disk):
        self.disk = disk
        self.n = 0

    def __len__(self):
        return self.n

    def append(self, row):
        d = self.disk
        if d.phase != 'evolution':
            raise ValueError('E row outside output phase')
        if self.n:
            d.out(b',')
        d.append_route(d.out, life.encode(row), 'E')
        self.n += 1


class Stream(life.Disk):
    def open_routes(self, header, clock):
        self.raw_header = life.encode(header)
        self.clock = clock
        self.pending_routes = self.path.with_suffix('.pending').open('xb', buffering=1 << 20)
        self.out = life.Writer(self.pending_routes)
        self.out(self.raw_header[:-1] + b',"per_pts":{')
        self.phase = 'proposal'
        self.first = True
        self.evo = EvolutionSink(self)
        self.buffered = self.next_frame = 0
        self.spatial_pts = None
        self.groups = OrderedDict()
        self.last = None
        self.current = None
        self.stats['pending_cap'] = self.pending_cap

    def item(self, item):
        i,j = item['frame_indices']
        if (self.phase != 'proposal' or self.current is not None or not 0 <= i < j < len(self.clock)
                or (self.last is not None and (i,j) <= self.last)
                or item['pts'] != [self.clock[t]['pts'] for t in (i,j)]):
            raise ValueError('unexpected pair order or address')
        self.current = (i,j)
        super().item(item)

    def insert(self, t, p, b, c=None):
        if t not in ('proposal', 'spatial'):
            return super().insert(t,p,b,c)
        if t != self.phase:
            raise ValueError('late route')
        if t == 'spatial' and (self.spatial_pts is None or p not in self.spatial_pts):
            raise ValueError('target outside native window')
        if p not in self.groups:
            self.groups[p] = [[], 0, False]  # hot prefix, spilled count, closed
        g = self.groups[p]
        if g[2]:
            raise ValueError('update after last use')
        if g[1] or self.buffered + len(b) > self.pending_cap:
            # After overflow, keep this key's entire tail in insertion order.
            super().insert(t,p,b,c)
            g[1] += 1
            self.stats[t+'_spill_rows'] += 1
        else:
            g[0].append((b,c))
            self.buffered += len(b)
            self.stats[t+'_direct_bytes'] += len(b)
            peak = t+'_peak_encoded'
            self.stats[peak] = max(self.stats[peak], self.buffered)

    def complete_pair(self, i, j, remaining):
        if self.current != (i,j):
            raise ValueError('missing comparison')
        self.last, self.current = self.current, None
        for k in (i,j):
            p = self.clock[k]['pts']
            if remaining[k] < 0:
                raise ValueError('unplanned endpoint')
            if not remaining[k] and p in self.groups:
                self.groups[p][2] = True
        self.drain()

    def drain(self):
        # A later group may already be closed. Never pass an open predecessor:
        # native dict order is first observation, NOT sorted PTS.
        t = self.phase
        w, cpu = time.perf_counter(), time.process_time()
        while self.groups:
            p = next(iter(self.groups))
            if not self.groups[p][2]:
                break
            hot, spilled, _ = self.groups.pop(p)
            self.out((b'' if self.first else b',') + life.encode(str(p)) + b':[')
            self.first = False
            n = 0
            for raw,c in hot:
                if n:
                    self.out(b',')
                self.append_route(self.out,raw,c)
                self.buffered -= len(raw)
                n += 1
            if spilled:
                for raw,c in self.read(t,p):
                    if n:
                        self.out(b',')
                    self.append_route(self.out,raw,c)
                    n += 1
            if not n or n != len(hot)+spilled:
                raise ValueError('incomplete output group')
            self.out(b']')
            self.stats[t+'_groups'] += 1
            self.stats[t+'_rows'] += n
        self.stats[t+'_drain_wall'] += time.perf_counter()-w
        self.stats[t+'_drain_cpu'] += time.process_time()-cpu

    def start_spatial(self, remaining):
        if (self.current or self.groups or self.buffered or any(remaining.values())
                or self.stats['proposal_rows'] != sum(self.totals.values())*2):
            raise ValueError('incomplete pair frontier')
        self.out(b'},"domains_by_pts":{')
        self.first = True
        self.phase = 'spatial'

    def window(self, fs):
        if self.phase != 'spatial' or self.spatial_pts is not None or not fs:
            raise ValueError('unexpected spatial window')
        self.spatial_pts = set()
        for frame in fs:
            i = self.next_frame
            if frame['source_frame'] != i or self.clock[i]['pts'] != frame['pts']:
                raise ValueError('spatial support gap or repeat')
            self.spatial_pts.add(frame['pts'])
            self.next_frame += 1

    def end_window(self):
        if self.spatial_pts is None:
            raise ValueError('no spatial window')
        for g in self.groups.values():
            g[2] = True
        self.drain()
        self.spatial_pts = None

    def start_evolution(self):
        if self.groups or self.buffered or self.spatial_pts is not None:
            raise ValueError('incomplete spatial output')
        self.out(b'},"evolution":[')
        self.phase = 'evolution'

    def publish(self, header, evol):
        if (self.phase != 'evolution' or life.encode(header) != self.raw_header
                or self.next_frame != (len(self.clock) if 'spatial' in header['enabled'] else 0)
                or self.count['E'] != len(self.evo) or self.count['spatial'] != len(self.domains)
                or any(self.count[k] != v for k,v in self.totals.items())):
            raise ValueError('incomplete routing or invalid header')
        self.out(b']}')
        self.stats['routes'] = self.out.finish()
        self.pending_routes.close()
        self.db.commit()
        self.header = header
        self.path.with_suffix('.pending').replace(self.path)
        self.phase = 'done'
        self.stop('publish_routes')
        self.finish_measurements(evol)
        self.stop('finish_gzip')

    def close(self):
        try:
            if hasattr(self,'pending_routes'):
                self.pending_routes.close()
        finally:
            super().close()


@contextmanager
def activate(cap=2 << 20, pending_cap=128 << 20):
    """cap: URO-05 witness cache per arm. pending_cap: logical payload bytes."""
    if sha256(Path(life.__file__).read_bytes()).hexdigest() != LOCK:
        raise ValueError('wrong lifecycle source')
    if type(pending_cap) is not int or pending_cap < 0:
        raise ValueError('invalid pending capacity')
    class Configured(Stream):
        pass
    Configured.pending_cap = pending_cap
    with patch.object(life,'Disk',Configured), patch.object(life,'replace_rel',rewrite), life.activate(cap=cap) as stats:
        yield stats
