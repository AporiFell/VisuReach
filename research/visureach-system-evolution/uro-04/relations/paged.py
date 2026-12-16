"""Task-private storage adapter for pinned EW's unrestricted whole-input relations."""
from collections import OrderedDict, Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile
from unittest.mock import patch
import inspect, json, os, subprocess

REL = '96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f'
SPA = '07e7d03b19b0beca6d17672fb070ab8d43ccbd69d80489287b7394fb9866bdec'

class Plane:
    def __init__(self, owner, channel):
        self.owner, self.channel = owner, channel

    def __len__(self):
        return len(self.owner.hashes)

    def __getitem__(self, i):
        return self.owner.read(i)[self.channel]

class Row(dict):
    """SpatialStudy metadata is retained in order; its heavy fields are paged."""
    def __init__(self, fields, pages):
        super().__init__(fields)
        self.pages = pages

    def __getitem__(self, key):
        if key in ('gray','rgb'):
            return self.pages.read(self['source_frame'])[int(key=='gray')]
        return super().__getitem__(key)

class Photos:
    """Same per-frame transform as paired_endpoints; bounded float cache."""
    def __init__(self, fs, owner):
        self.fs, self.owner = fs, owner
        self.cache = OrderedDict()

    def __getitem__(self, i):
        import cv2, numpy as np
        if i not in self.cache:
            if len(self.cache) == self.owner.capacity:
                self.cache.popitem(last=False)
            image = self.fs[i]['rgb']
            pixel = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb).astype(np.float32) / 255
            self.cache[i] = pixel
            self.owner.stats['photo_transforms'] += 1
            self.owner.maximize('photo_cache_peak_bytes', len(self.cache)*pixel.nbytes)
        self.cache.move_to_end(i)
        return self.cache[i]

class Pages:
    def __init__(self, spool, capacity, stats, progress):
        if type(capacity) is not int or capacity < 1 or stats:
            raise ValueError('positive capacity and fresh statistics required')
        self.spool, self.capacity, self.stats, self.progress = spool, capacity, stats, progress
        self.cache, self.hashes = OrderedDict(), []
        self.stats.update(capacity=capacity, frames=0, hits=0, misses=0,
            raw_cache_peak_bytes=0, photo_cache_peak_bytes=0, photo_transforms=0,
            spool_bytes=0, spool_read_bytes=0, pairs_done=0, across_pages=0,
            across_native_windows=0, spatial_windows_done=0, closed=False)

    def maximize(self, name, n):
        self.stats[name] = max(self.stats.get(name,0), int(n))

    def save(self, step):
        self.stats['step'] = step
        self.stats['allocated_bytes'] = os.fstat(self.spool.fileno()).st_blocks * 512
        if self.progress is not None:
            p = self.progress.with_suffix('.tmp')
            p.write_text(json.dumps(self.stats))
            p.replace(self.progress)

    def ingest(self, stream, size, n):
        import cv2, numpy as np
        if self.hashes:
            raise RuntimeError('one source per adapter')
        self.width, self.height = size
        self.stride = self.width*self.height*4
        space = os.fstatvfs(self.spool.fileno())
        if space.f_frsize * space.f_bavail < self.stride * n:
            raise OSError('insufficient storage for complete support; no partial admission')
        for image in stream:
            if image.dtype != np.uint8 or image.shape != (self.height,self.width,3):
                raise ValueError('incompatible raster')
            gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            data = image.tobytes() + gray.tobytes()
            if self.spool.write(data) != self.stride:
                raise OSError('short spool write')
            self.hashes.append(sha256(data).digest())
            self.stats['frames'] += 1
            self.stats['spool_bytes'] += self.stride
            if len(self.hashes) % 128 == 0:
                self.save('decode')
        if len(self.hashes) != n:
            raise ValueError('incomplete raster support')
        self.spool.flush()
        self.save('decoded')
        return Plane(self,0), Plane(self,1), n

    def read(self, i):
        import numpy as np
        if not 0 <= i < len(self.hashes):
            raise IndexError(i)
        if i in self.cache:
            self.stats['hits'] += 1
            self.cache.move_to_end(i)
            return self.cache[i]
        if len(self.cache) == self.capacity:
            self.cache.popitem(last=False)
        data = os.pread(self.spool.fileno(), self.stride, i*self.stride)
        if len(data) != self.stride or sha256(data).digest() != self.hashes[i]:
            raise OSError('missing, damaged or displaced raster')
        pixels = np.frombuffer(data, np.uint8)
        cut = self.height*self.width*3
        self.cache[i] = (pixels[:cut].reshape(self.height,self.width,3),
                         pixels[cut:].reshape(self.height,self.width))
        self.stats['misses'] += 1
        self.stats['spool_read_bytes'] += len(data)
        self.maximize('raw_cache_peak_bytes',len(self.cache)*self.stride)
        return self.cache[i]

    def plan(self, pairs):
        self.remaining = Counter(k for pair in pairs for k in pair)
        self.stats['pairs_planned'] = len(pairs)
        self.save('pairs')

    def mark(self, i, j, clock, cache):
        for k in (i,j):
            self.remaining[k] -= 1
            if self.remaining[k] == 0:  # Only GFTT and SIFT at those endpoints use these keys.
                cache.pop(('gftt',k),None)
                cache.pop(('sift',k),None)
        self.stats['pairs_done'] += 1
        self.stats['across_pages'] += int(i//self.capacity != j//self.capacity)
        self.stats['across_native_windows'] += int(clock[i]['seconds']//30 != clock[j]['seconds']//30)
        if self.stats['pairs_done'] % 32 == 0:
            self.save('pairs')

    def spatial(self):
        self.stats['spatial_windows_done'] += 1
        self.save('spatial')

def change(src, old, new):
    if src.count(old) != 1:
        raise ValueError('EW source anchor mismatch')
    return src.replace(old,new)

def build(fn, expected, pages, extra=None):
    if sha256(Path(inspect.getfile(fn)).read_bytes()).hexdigest() != expected:
        raise ValueError('unpinned EW file')
    src = inspect.getsource(fn)
    if expected == SPA:
        src = change(src, 'photos = [cv2.cvtColor(f["rgb"], cv2.COLOR_BGR2YCrCb).astype(np.float32) / 255 for f in fs]',
                     'photos = Photos(fs, pages)')
    else:
        a = src.index('    requested = sorted(ordinals)')
        b = src.index('    if guarded_box is not None:', a)
        src = src[:a] + """    if scoped or roi is not None or root_cache is not None or shared_rasters is not None or shared_grays is not None:
        raise ValueError("only whole-frame uncached requests")
    rasters, grays, decoded_count = pages.ingest(raster_stream(video, size, len(clock)), size, len(clock))

""" + src[b:]
        src = change(src,'    for (i, j), modes in sorted(by_pair.items()):',
                     '    pages.plan(by_pair)\n    for (i, j), modes in sorted(by_pair.items()):')
        src = change(src,'            items.append(item)','            items.append(item)\n        pages.mark(i, j, clock, cache)')
        src = change(src,'    evol = {k: build_evolution', "    pages.save('evolution')\n    evol = {k: build_evolution")
        src = change(src,'    domains: list[dict] = []', "    pages.save('spatial')\n    domains: list[dict] = []")
        src = change(src,'windows[int(r["seconds"] // 30)].append(', 'windows[int(r["seconds"] // 30)].append(Row(')
        src = change(src,'                    "rgb": rasters[i],\n                    "gray": grays[i],\n','')
        src = change(src,'| quality(grays[i])','| quality(grays[i]), pages)')
        src = change(src,'    domains_by_pts: dict', "            pages.spatial()\n    pages.save('routes')\n    domains_by_pts: dict")
    env = dict(fn.__globals__, pages=pages, Photos=Photos, Row=Row, **(extra or {}))
    exec(compile(src, '<pinned EW storage adapter>', 'exec'), env)
    return env[fn.__name__]

@contextmanager
def installed(ew, stats, *, capacity=8, progress=None, spool_root=None):
    from measurements import external_lock
    from evidenweft_runtime import relations as rel
    if spool_root is not None:
        # Operator configuration, never supplied through a video or an Agent request.
        spool_root = Path(spool_root).resolve(strict=True)
        if not spool_root.is_dir():
            raise NotADirectoryError(spool_root)
        fs = subprocess.check_output(['stat','-f','-c','%T','--',spool_root], text=True).strip()
        if fs in ('tmpfs','ramfs'):
            raise ValueError('select a disk-backed spill root')
    with external_lock, TemporaryFile(buffering=0, dir=spool_root) as spool:
        if ew.compute_relations is not rel.compute_relations:
            raise ValueError('unsupported relation implementation')
        pages = Pages(spool,capacity,stats,progress)
        if spool_root is not None:
            stats['spill_type'] = fs
        paired = build(rel.paired_endpoints,SPA,pages)
        replacement = build(rel.compute_relations,REL,pages,dict(paired_endpoints=paired))
        try:
            with patch.object(ew,'compute_relations',replacement):
                yield
            if stats['pairs_done'] != stats.get('pairs_planned') or any(pages.remaining.values()):
                raise ValueError('incomplete comparison support')
            pages.save('returned')
        finally:
            pages.cache.clear()
            spool.close()
            stats['closed'] = spool.closed
