"""A: task-local resident images and compact, ordered live byte records.

Only for the pinned, whole-source URO-05 joint worker. No disk state DB.
Admission failure aborts this arm; never truncate a source or discard output.
"""
from array import array
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

import lifecycle as u5
import paged

U5 = 'a4551f56f7b553c8716be2fc73f8cb7ac55bf81b44ec0a8bdb8965c50bf0cd22'
PROBE = '015477f0e60623310f5e6df7fe630c898cc0406d17d8824f1b188bec23e93e64'
RASTER_LIMIT = 384 << 20
STATE_LIMIT = 768 << 20
RECORD_LIMIT = 1_000_000


class Resident(paged.Pages):
    def ingest(self, stream, size, n):
        import cv2, numpy as np
        if self.hashes:
            raise RuntimeError('one source per adapter')
        self.width, self.height = size
        self.stride = self.width*self.height*4
        if n*self.stride > RASTER_LIMIT or n > RECORD_LIMIT:
            raise MemoryError('A raster budget: choose a bounded external path')
        for image in stream:
            if len(self.hashes) >= n or image.dtype != np.uint8 or image.shape != (self.height,self.width,3):
                raise ValueError('incompatible raster')
            gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            data = image.tobytes() + gray.tobytes()
            pixels = np.frombuffer(data,np.uint8)
            cut = self.width*self.height*3
            self.cache[len(self.hashes)] = (pixels[:cut].reshape(self.height,self.width,3),
                                            pixels[cut:].reshape(self.height,self.width))
            self.hashes.append(sha256(data).digest())
            self.stats['frames'] += 1
            self.maximize('raw_cache_peak_bytes',len(self.cache)*self.stride)
            if len(self.hashes)%128 == 0:
                self.save('decode')
        if len(self.hashes) != n:
            raise ValueError('incomplete raster support')
        self.stats['resident_frames'] = n
        self.save('decoded')
        return paged.Plane(self,0), paged.Plane(self,1), n

    def read(self,i):
        if not 0 <= i < len(self.hashes):
            raise IndexError(i)
        self.stats['hits'] += 1
        return self.cache[i]

    def save(self, step):
        if step == 'routes':
            self.cache.clear()  # after all spatial windows, before route emission
        super().save(step)


class QuickPages(u5.Pages):
    def __getitem__(self, slc):
        start,end,step = slc.indices(len(self))
        if step!=1 or end-start > 256:
            raise ValueError('expected native page request')
        out = []
        offsets,checksums = self.obj.offsets[self.channel]
        with self.obj.path.open('rb') as f:
            if os.fstat(f.fileno()).st_size != self.obj.stats['routes']['length']:
                raise OSError('routes size mismatch')
            for j in range(start,end):
                off,n = offsets[2*j:2*j+2]
                raw = u5.validate(os.pread(f.fileno(),n,off),checksums[32*j:32*j+32])
                out.append(json.loads(raw))
                self.obj.stats['page_bytes'] += len(raw)
        self.obj.stats['page_reads'] += 1
        return out


class Memory(u5.Disk):
    def __init__(self, folder, stats, cap):
        self.stats, self.cap = stats,cap
        self.blocks = defaultdict(dict)
        self.uniq = set()
        self.offsets = defaultdict(lambda: (array('Q'),bytearray()))
        self.count, self.totals = Counter(),Counter()
        self.domains = u5.Domains(self)
        self.evo = u5.Sequence(self,'evo')
        self.witnesses = {}
        self.path = self.pending = None
        self.i = self.live = self.n = 0
        self.start = time.process_time(),time.perf_counter()

    def stop(self, stage):
        cpu,wall = self.start
        self.stats[stage+'_cpu'] = time.process_time()-cpu
        self.stats[stage+'_wall'] = time.perf_counter()-wall
        self.stats[stage+'_db'] = 0
        self.stats[stage+'_live_payload'] = self.live
        self.start = time.process_time(),time.perf_counter()

    def reserve(self,n):
        self.live += n
        self.n += 1
        if self.live > STATE_LIMIT or self.n > RECORD_LIMIT:
            raise MemoryError('A state budget; no incomplete materialization')
        self.stats['peak_charged_payload'] = max(self.live,self.stats['peak_charged_payload'])

    def insert(self,t,p,b,c=None):
        # The two proposal endpoints hold references to the same immutable
        # bytes. Conservative accounting charges both until individually retired.
        self.reserve(len(b))
        self.blocks[t].setdefault(p,[]).append((b,c))
        self.stats[t+'_stored_bytes'] += len(b)
        self.stats['max_record'] = max(self.stats['max_record'],len(b))

    def keys(self,t):
        # Called once: after the whole endpoint bucket has been consumed,
        # later right/third endpoints are strictly greater. Route buckets
        # likewise have exactly one native-order publisher.
        buckets = self.blocks[t]
        for p in tuple(buckets):
            yield p
            self.live -= sum(len(raw) for raw,_ in buckets.pop(p))
            self.stats[t+'_retired_buckets'] += 1

    def read(self,t,p):
        for raw,c in self.blocks[t].get(p,()):
            self.stats[t+'_read_bytes'] += len(raw)
            yield raw,c

    def __contains__(self,key):
        return key in self.uniq

    def add(self,key):
        self.reserve(len(u5.encode(key)))
        self.uniq.add(key)

    def append_route(self,write,raw,channel):
        if channel is not None:
            self.reserve(48)
            offsets,checksums = self.offsets[channel]
            offsets.extend((write.logical,len(raw)))
            checksums.extend(sha256(raw).digest())
            self.count[channel] += 1
        write(raw)

    def close(self):
        if getattr(self,'f',None) and not self.f.closed:
            self.f.close()
        self.blocks.clear()
        self.uniq.clear()
        self.offsets.clear()
        self.witnesses.clear()
        self.stats['db_bytes'] = 0


def spatial_change(src,old,new):
    src = paged.change(src,old,new)
    if old.startswith('photos = ['):
        # Three finite channels. abs canonicalizes signed zero; both maximum
        # operations select exact operands. Same dtype and point support.
        for expr in ('signed','signed - offsets'):
            src = paged.change(src, 'np.max(np.abs('+expr+'), axis=2)',
                               'max3(np.abs('+expr+'))')
        src = paged.change(src, '    photos = Photos(fs, pages)', '''    def max3(a):
        if a.shape[2] != 3:
            raise ValueError('expected three channels')
        return np.maximum(np.maximum(a[:,:,0],a[:,:,1]),a[:,:,2])
    photos = Photos(fs, pages)''')
    return src


@contextmanager
def activate():
    import measurements
    if sha256(Path(u5.__file__).read_bytes()).hexdigest()!=U5:
        raise ValueError('wrong lifecycle pin')
    original = u5.replace_rel
    def rewrite(src,disk,mode,change):
        import pair_probe
        if sha256(Path(pair_probe.__file__).read_bytes()).hexdigest()!=PROBE:
            raise ValueError('wrong prefix probe pin')
        disk.prep,disk.tail = pair_probe.split()
        src = original(src,disk,mode,change)
        src = change(src,'arms["R1"] = relation_rows(plain, a, b, None, None, fit)',
                     'arms["R1"] = disk.tail(disk.prep(plain), a, b, None, None, fit)')
        src = change(src,'            for arm in ("R3", "R4"):\n                if arm not in active_arms:',
                     '            ranked = None\n            for arm in ("R3", "R4"):\n                if arm not in active_arms:')
        src = change(src,'                        arms[arm] = relation_rows(coherent, a, b, reference if arm == "R4" else None, hulls, fit)',
                     '''                        if ranked is None:
                            ranked = disk.prep(coherent)
                            disk.stats["group_prefixes"] += 1
                        else:
                            disk.stats["group_prefix_hits"] += 1
                        arms[arm] = disk.tail(ranked, a, b, reference if arm == "R4" else None, hulls, fit)''')
        # Whole U4 adapters reject persistent caches. The b64 encoding of
        # tracks is otherwise written to a dirty buffer that has no consumer.
        src = change(src,'                    dirty_by_win[win].setdefault(pair_key, {})["tracks"] = [_encode_tracks(a, b, error, methods), counts]',
                     '                    disk.stats["dead_track_encodings_avoided"] += 1')
        return src

    with measurements.external_lock, ExitStack() as stack:
        publish = paged.change(inspect.getsource(u5.Disk.publish),'        self.db.commit()',
            '        self.stats["index_rows"] = sum(self.count.values())')
        stack.enter_context(patch.object(Memory,'publish',u5.construct(u5.Disk.publish,publish)))
        stack.enter_context(patch.object(paged,'Pages',Resident))
        for name,value in [('Disk',Memory),('Pages',QuickPages),('replace_rel',rewrite)]:
            stack.enter_context(patch.object(u5,name,value))
        stats = stack.enter_context(u5.activate())
        # Generated build has private globals; only the pinned SPA branch
        # triggers the three-channel rewrite.
        paged.build.__globals__['change'] = spatial_change
        yield stats
