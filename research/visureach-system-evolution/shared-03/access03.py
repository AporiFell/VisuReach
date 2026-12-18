"""Exact, speculative, all-or-nothing access to analysis rasters only."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from closure import wire
from planner import require

WORKER = Path(__file__).with_name('worker03.py')
PREROLL, SPAN, TARGETS, WINDOWS, WORK = 300, 384, 96, 8, 1536
DEADLINE = 2.5


def windows(media, ids):
    """Merge overlap or a short gap. Never walk distant intervening GOPs."""
    if len(ids) > TARGETS:
        return []
    groups = []
    for i in ids:
        key = media.key[i]
        if not (0 <= key <= i and i - key <= PREROLL and media.key[key] == key):
            return []
        if (groups and i - groups[-1][0] < SPAN and
                key <= groups[-1][1][-1] + 8):
            groups[-1][1].append(i)
        else:
            groups.append((key, [i]))
    if len(groups) > WINDOWS or sum(g[-1] - k + 1 for k, g in groups) > WORK:
        return []
    plan = []
    spare = WORK - sum(g[-1] - k + 1 for k, g in groups)
    for key, targets in groups:
        # A decoded I picture may not be a container random access point.
        # Permit an earlier indexed key only inside this same bounded envelope.
        start = key
        while start > 0:
            prev = media.key[start - 1]
            if (prev < 0 or prev >= start or targets[0] - prev > PREROLL or
                    targets[-1] - prev >= SPAN or start - prev > spare):
                break
            spare -= start - prev
            start = prev
        plan.append((start, media.clock[key]['pts'],
                     [[media.clock[j]['pts'], media.key[j] == j]
                      for j in range(start, targets[-1] + 1)], targets))
    return plan


def attempt(media, size, ids, hashes, plan, timeout=DEADLINE):
    """Each attempt stages all windows before publishing a single raster."""
    rows = sum(len(w[2]) for w in plan)
    limits = dict(frames=rows, packets=rows + 24 * len(plan))
    spec = dict(source=str(media.path), size=size, tb=media.meta['time_base'],
                shape=[media.meta['width'], media.meta['height']], windows=plan, **limits)
    start = time.monotonic()
    event = dict(kind='bounded', windows=len(plan), requested=len(ids), cap=limits,
                 decoded=None, packets=None, reject=None)
    media.guard()
    result = None
    try:
        p = subprocess.run([sys.executable, '-B', str(WORKER)], input=wire(spec),
                           capture_output=True, timeout=timeout, check=True)
        line, payload = p.stdout.split(b'\n', 1)
        r = json.loads(line)
        event.update(decoded=r['decoded'], packets=r['packets'])
        if r['error']:
            event['reject'] = r['error']
        else:
            w, h = size
            order = [[i, media.clock[i]['pts']] for i in ids]
            if (r['order'] != order or not len(ids) <= r['decoded'] <= rows or r['packets'] > limits['packets']
                    or len(payload) != w*h*3*len(ids)):
                event['reject'] = 'order_or_count'
            else:
                batch = np.frombuffer(payload, np.uint8).reshape(len(ids), h, w, 3)
                if any(sha256(b).digest() != hashes[i] for i, b in zip(ids, batch, strict=True)):
                    event['reject'] = 'pixels'
                else:
                    # Independent pages: one LRU entry cannot pin the whole batch.
                    result = [b.copy() for b in batch]
    except subprocess.TimeoutExpired:
        event['reject'] = 'deadline'
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        event['reject'] = 'transport'
    event['wall'] = time.monotonic() - start
    media.guard()
    media.events.append(event)
    return result


class Reader:
    def __init__(self, media, size, frozen, hashes):
        self.media, self.size, self.frozen, self.hashes = media, size, frozen, hashes

    def read(self, path, size, count, *, ordinals):
        m = self.media
        m.guard()
        ids = list(ordinals)
        require(path == m.path and size == self.size and len(ids) == count > 0 and
                ids == sorted(set(ids)) and all(type(i) is int and 0 <= i < len(m.clock)
                                               for i in ids), 'invalid analysis support')
        sealed = len(self.hashes) == len(m.clock)
        plan = windows(m, ids) if sealed else []
        if plan and size[0] == 320 and size[1] <= 720:
            batch = attempt(m, size, ids, self.hashes, plan)
            if batch is not None:
                yield from batch
                return
        m.guard()
        m.events.append(dict(kind='walk', requested=count,
                             reason='unsealed' if not sealed else 'limits' if not plan else 'reject'))
        frames = self.frozen(path, size, count, ordinals=ids)
        for i, bgr in zip(ids, frames, strict=True):
            if sealed:
                require(sha256(bgr).digest() == self.hashes[i], 'incompatible sequential pixels')
            yield bgr
        m.guard()
