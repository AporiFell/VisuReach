"""Single decoder -> original clock rows, pixel seals, native DACF and optional Gray."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from queue import SimpleQueue, Empty
import re
import shutil
import subprocess
from threading import Thread, Timer
import time
from types import SimpleNamespace

import cv2
import numpy as np

from adaptive import ClockLease, LRU, seal
from closure import digest, wire
from media02 import CLOCK_LIMIT, Media, REL_HASH
from planner import require
from seek.lease import stamp
from shared import clone

REFERENCE = Path(__file__).with_name('results') / 'certify.jsonl'
ROW = re.compile(rb'\] n:\s*(\d+) pts:\s*(-?\d+) pts_time:\S+\s+duration:\s*(\d+) '
                 rb'duration_time:\S+.*? s:(\d+)x(\d+) i:\S+ iskey:([01]) ')
BASE = re.compile(rb'config in time_base: (\d+/\d+),')


def metadata(probe, path):
    # Header only. No -show_frames or packet traversal.
    raw = subprocess.check_output([str(probe), '-v', 'error', '-protocol_whitelist', 'file',
        '-select_streams', 'v', '-show_entries',
        'stream=index,width,height,time_base,nb_frames:stream_side_data=rotation',
        '-of', 'json', str(path)], timeout=12, stderr=subprocess.DEVNULL)
    s, = json.loads(raw)['streams']
    n = int(s.pop('nb_frames'))
    require(s['index'] == 0 and Fraction(s['time_base']) > 0 and 1 <= n <= 150000 and
            not any(x.get('rotation') for x in s.get('side_data_list', [])), 'unsupported header')
    return s, n


def messages(stderr, queue, limit):
    # Drain concurrently with stdout. Malformed/missing records invalidate the run.
    rows = 0
    try:
        for line in stderr:
            if b'Parsed_showinfo_' not in line:
                continue
            if b'config in time_base:' in line:
                queue.put(BASE.search(line)[1].decode())
            elif b'] n:' in line:
                rows += 1
                if rows > limit:
                    raise ValueError('extra frame metadata')
                match = ROW.search(line)
                if not match:
                    raise ValueError('unexpected frame metadata')
                queue.put(tuple(map(int, match.groups())))
    except (ValueError, TypeError, OSError):
        queue.put('invalid')
    finally:
        queue.put(None)


class Incoming(list):
    """Feed the pinned zip(clock, rasters, strict=True) one confirmed pair at a time."""
    def __init__(self, owner, stream, n, size, pipe, queue):
        super().__init__()
        self.owner, self.stream, self.n = owner, stream, n
        self.size, self.pipe, self.queue = size, pipe, queue
        self.base = float(Fraction(stream['time_base']))
        self.keys, self.frames = [], []
        self.current = None

    def __len__(self):
        return self.n

    def __iter__(self):
        width, height = self.size
        require(self.queue.get(timeout=12) == self.stream['time_base'], 'filter time base')
        last = -1
        for i in range(self.n):
            if i % 96 == 0:
                self.owner.guard()
            payload = self.pipe.read(width * height * 3)
            require(len(payload) == width * height * 3, 'short raster')
            record = self.queue.get(timeout=10)
            require(type(record) is tuple, 'short clock')
            idx, pts, duration, w, h, key = record
            sec, dur = f'{pts*self.base:.6f}', f'{duration*self.base:.6f}'
            require(idx == i and abs(pts) < 2**53 and
                    (w, h) == (self.stream['width'], self.stream['height']) and
                    (not i or (pts > self[-1]['pts'] and float(sec) > self[-1]['seconds'])),
                    'unstable timestamp or raster')
            if key:
                last = i
            self.keys.append(last)
            self.frames.append(dict(key_frame=key, pts=pts, pts_time=sec, duration_time=dur,
                                    width=w, height=h))
            row = dict(frame=i, pts=pts, seconds=float(sec), duration=float(dur))
            self.append(row)
            self.owner.hashes.append(sha256(payload).digest())
            self.current = np.frombuffer(payload, np.uint8).reshape(height, width, 3)
            yield row
        require(last >= 0 and self[-1]['duration'] > 0 and not self.pipe.read(1)
                and self.queue.get(timeout=10) is None, 'incomplete EOF or extra output')
        self.current = None

    def rasters(self, path, size, count):
        require(path == self.owner.path and self.size == size and self.n == count, 'raster recipe')
        for i in range(count):
            require(list.__len__(self) == i+1 and self.current is not None, 'clock/raster order')
            yield self.current


class Capture:
    def __init__(self, gray):
        self.gray, self.seen = gray, 0

    def __getattr__(self, name):
        return getattr(cv2, name)

    def cvtColor(self, bgr, code):
        require(code == cv2.COLOR_BGR2GRAY, 'unreviewed conversion')
        gray = cv2.cvtColor(bgr, code)
        if self.gray.limit:
            self.gray[self.seen] = gray
        self.seen += 1
        return gray


class Fused(Media):
    def __init__(self, path, grant, authorize, hashes, mib):
        super().__init__(path, grant, authorize)
        require(type(mib) is int and 0 <= mib <= 4096, 'invalid Gray ceiling')
        self.decoder = Path(shutil.which('ffmpeg')).resolve(strict=True)
        self.build = stamp(self.decoder)
        self.gray = LRU(mib << 20)
        self.hashes, self.scan = hashes, None

    def guard(self, content=False):
        super().guard(content)
        require(stamp(self.decoder) == self.build, 'decoder changed')

    def close(self):
        self.gray.clear()
        self.hashes.clear()
        self.scan = None
        super().close()

    def attach(self, rel, path, expected):
        from evidenweft_runtime import indexing
        self.guard(content=True)
        require(self.path == path and expected == self.grant.source and seal(rel.__file__) == REL_HASH
                and seal(indexing.__file__) ==
                'd88ea3eab37c8a7c419eba559ed52accb59304cdb46bdea9db765405ae796fac',
                'foreign fusion bindings')
        refs = {r['source']: r for r in map(json.loads, REFERENCE.read_text().splitlines())}
        start = time.monotonic()
        try:
            result = self.build_scan(indexing, refs[expected])
        except (ValueError, KeyError, Empty, OSError, subprocess.SubprocessError) as exc:
            self.gray.clear()
            self.hashes.clear()
            self.scan = self.clock = self.raw = self.meta = self.key = None
            self.guard(content=True)
            self.events.append(dict(kind='fusion_fallback', reason=type(exc).__name__,
                                    wall=time.monotonic()-start))
            return super().attach(rel, path, expected)
        self.guard(content=True)
        self.events.append(dict(kind='fused', frames=len(self.clock), keys=digest(self.key),
            bgr=sha256(b''.join(self.hashes)).hexdigest(), gray_bytes=self.gray.n,
            raw_bytes=len(self.raw), wall=time.monotonic()-start))
        return result

    def build_scan(self, ix, ref):
        s, n = metadata(self.probe, self.path)
        size = (320, max(8, round(s['height']*320/s['width'])))
        require(n == ref['frames'] and list(size) == ref['analysis'], 'header drift')
        cmd = [str(self.decoder), '-v', 'info', '-nostats', '-nostdin', '-xerror',
               '-protocol_whitelist', 'file', '-threads', '1', '-filter_threads', '1',
               '-noautorotate', '-copyts', '-i', str(self.path), '-map', '0:v:0',
               '-vf', f'showinfo=checksum=0,scale=320:{size[1]},format=bgr24',
               '-fps_mode', 'passthrough', '-threads:v', '1', '-f', 'rawvideo', '-']
        capture, queue = Capture(self.gray), SimpleQueue()
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            drain = Thread(target=messages, args=(proc.stderr, queue, n), daemon=True)
            drain.start()
            timer = Timer(360, proc.kill)
            timer.start()
            try:
                incoming = Incoming(self, s, n, size, proc.stdout, queue)
                native = clone(ix.low_level_scan, raster_stream=incoming.rasters, cv2=capture)
                scan = native(self.path, s, incoming)
                require(proc.wait(timeout=10) == 0, 'fusion decoder error')
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                drain.join()
        clock = incoming[:]
        require(len(clock) == capture.seen == scan['raster_count'] == n
                and scan['frames'] == clock and len(scan['edges']) == n-1, 'DACF coverage')
        meta = dict(width=s['width'], height=s['height'], time_base=s['time_base'],
                    sha256=self.grant.source, start=clock[0]['seconds'],
                    end=clock[-1]['seconds'] + clock[-1]['duration'], source_frame_count=n)
        require(digest([meta, clock]) == ref['binding'], 'native clock mismatch')
        require(digest(incoming.keys) == ref['keys'], 'key map mismatch')
        require(sha256(b''.join(self.hashes)).hexdigest() == ref['bgr'], 'pixel stream mismatch')
        raw = wire(dict(streams=[s], frames=incoming.frames))
        require(len(raw) <= CLOCK_LIMIT, 'publication limit')
        self.raw, self.raw_sha = raw, sha256(raw).hexdigest()
        self.meta, self.clock, self.key, self.scan = meta, clock, tuple(incoming.keys), scan
        return ClockLease(SimpleNamespace(probe_source=lambda p: (meta, clock)),
                          self.path, self.grant.source)
