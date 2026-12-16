"""URO-05. Per-task spill and exact consumer frontiers, pinned *whole* EW only.

Use with activate() around URO-04's integrated window-native-hash call in an
isolated worker. Never checkpoint grants, never promote these records to proof.
"""
import inspect, itertools, json, os, sqlite3, tempfile, textwrap, time, zlib
from collections import Counter, OrderedDict, deque
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

HOST = '3ed215746d6bae75f0723348f1fca9cffaa7ff81d88e62a8525beea04984c430'
PAGED = '0c98dfe0f60091d35c71a4c4d7c1bb38d7b5b507926f0139b7281f648073c50e'

def encode(obj, ascii=False):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=ascii, allow_nan=False).encode()

def validate(raw, checksum):
    if sha256(raw).digest() != checksum:
        raise OSError('corrupt record')
    return raw

class Writer:
    def __init__(self, f, compress=False):
        self.f = f
        self.compressor = zlib.compressobj(1, wbits=31) if compress else None
        self.logical = self.physical = 0
        self.h, self.wire = sha256(), sha256()

    def _send(self, data):
        if not data:
            return
        if self.f.write(data) != len(data):
            raise OSError('short output write')
        self.physical += len(data)
        self.wire.update(data)

    def __call__(self, data):
        self.h.update(data)
        self.logical += len(data)
        self._send(data if self.compressor is None else self.compressor.compress(data))

    def finish(self):
        if self.compressor:
            self._send(self.compressor.flush())
        self.f.flush()
        return dict(length=self.physical, sha256=self.wire.hexdigest(),
                    plain=self.logical, plain_sha256=self.h.hexdigest())

class Witnesses:
    """Append once in native order. Exact endpoint lookup, no temporal truncation."""
    def __init__(self, store, arm):
        self.store = store
        self.arm = arm
        self.rejected = self.kept = self.retired = 0
        self.high_water = None
        self.cache = OrderedDict()
        self.bytes = 0
        self.frontier = None
        self.closed = False

    def extend(self, observations):
        if self.closed:
            raise RuntimeError('witness publication already closed')
        for row in observations:
            p,q = row['pts']
            if p >= q or (self.high_water is not None and p < self.high_water):
                raise ValueError('unsorted or non-positive interval')
            self.high_water = p
            if not row['witnessed']:
                self.rejected += 1
                continue
            # Exactly the fields read by build_evolution, _compatible_evolution
            # and shared_paths. Full measurement persists separately.
            kept = {k:row[k] for k in ('witnessed','pts','indices','root','key',
                    'state','reference','geometry','paths')}
            data = encode(kept)
            self.store.insert(self.arm, p, data)
            self.kept += 1

    def __getitem__(self, p):
        if not self.closed or self.frontier is None or p <= self.frontier:
            raise ValueError('invalid request behind last-use frontier')
        return self.read(p)

    def read(self,p):
        # Cache entire endpoint blocks only when the encoded size fits.
        # Objects are immutable to the native join implementation.
        s = self.store.stats
        if p in self.cache:
            self.cache.move_to_end(p)
            s['endpoint_hits'] += 1
            yield from self.cache[p][0]
            return
        s['endpoint_misses'] += 1
        buf, size = [], 0
        for raw, _ in self.store.read(self.arm, p):
            row = json.loads(raw)
            if row['pts'][0] != p:
                raise ValueError('misdirected endpoint')
            size += len(raw)
            if size <= self.store.cap:
                buf.append(row)
            yield row
        if size <= self.store.cap:
            while self.cache and (len(self.cache) >= 32 or self.bytes + size > self.store.cap):
                _, (_, n) = self.cache.popitem(last=False)
                self.bytes -= n
            self.cache[p] = buf,size
            self.bytes += size
            s['endpoint_cache_peak_encoded'] = max(self.bytes,s['endpoint_cache_peak_encoded'])

    def __iter__(self):
        if self.closed:
            raise RuntimeError('second join')
        self.closed = True
        for p in self.store.keys(self.arm):
            if self.frontier is not None and self.frontier >= p:
                raise ValueError('nonmonotone start')
            self.frontier = p
            for row in self.read(p):
                yield row  # every possible right/third lookup is strictly > p
                self.retired += 1
            if p in self.cache:
                self.bytes -= self.cache.pop(p)[1]
        if self.retired != self.kept:
            raise ValueError('incomplete last-use accounting')
        self.cache.clear()
        self.bytes = 0
        self.store.stats[self.arm+'_last_use'] = self.retired
        self.store.stats[self.arm+'_unwitnessed'] = self.rejected

class Sequence:
    def __init__(self, store, name):
        self.store, self.name = store, name
        self.n = 0

    def append(self,row):
        self.store.insert(self.name,0,encode(row,True))
        self.n += 1

    def raw(self):
        count = 0
        for raw,_ in self.store.read(self.name,0):
            count += 1
            yield raw
        if count != self.n:
            raise ValueError('incomplete sequence')

    def __iter__(self):
        return map(json.loads,self.raw())

    def __add__(self, other):
        return itertools.chain(self, other)

    def __len__(self):
        return self.n

class Pages:
    """Q6 request-local offset index. Survives the split between calls, not tasks."""
    def __init__(self, obj, channel):
        self.obj, self.channel = obj,channel

    def __len__(self):
        return self.obj.count[self.channel]

    def __getitem__(self, slc):
        start, end, step = slc.indices(len(self))
        if step != 1 or end-start > 256:
            raise ValueError('expected native page request')
        out = []
        with self.obj.path.open('rb') as f:
            if os.fstat(f.fileno()).st_size != self.obj.stats['routes']['length']:
                raise OSError('routes size mismatch')
            for off,n,h in self.obj.db.execute(
                'select off,n,h from ix where c=? and rn>=? and rn<? order by rn',
                (self.channel,start,end)):
                raw = validate(os.pread(f.fileno(), n, off),h)
                out.append(json.loads(raw))
                self.obj.stats['page_bytes'] += len(raw)
        if len(out) != end-start:
            raise OSError('incomplete page index')
        self.obj.stats['page_reads'] += 1
        return out

class Domains:
    def __init__(self, store):
        self.store = store
        self.n = 0
    def append(self, node):
        self.store.insert('spatial',node['measurement']['target_pts'],encode(node),'spatial')
        self.n += 1
    def __len__(self):
        return self.n

class Disk:
    def __init__(self, folder, stats, cap):
        self.stats = stats
        self.cap = cap
        self.dbfile = Path(folder)/'state.db'
        self.db = sqlite3.connect(self.dbfile)
        # Private disposable DB, not a crash checkpoint; partial files are never resumed.
        self.db.executescript("""
            pragma journal_mode=off;
            pragma synchronous=off;
            pragma temp_store=file;
            pragma mmap_size=0;
            pragma cache_size=-4096;
            create table blocks(id integer primary key, t text,p integer,b blob,h blob,c text);
            create index lookup on blocks(t,p,id);
            create table buckets(id integer primary key,t text,p integer,unique(t,p));
            create index seq on buckets(t,id);
            create table ix(c text,rn integer,off integer,n integer,h blob,primary key(c,rn)) without rowid;
            create table uniq(k blob primary key) without rowid;
        """)
        self.count, self.totals = Counter(),Counter()
        self.domains = Domains(self)
        self.evo = Sequence(self,'evo')
        self.witnesses = {}
        self.path = None
        self.i = 0
        self.pending = None
        self.start = time.process_time(),time.perf_counter()

    def stop(self, stage):
        cpu, wall = self.start
        self.stats[stage+'_cpu'] = time.process_time()-cpu
        self.stats[stage+'_wall'] = time.perf_counter()-wall
        self.stats[stage+'_db'] = self.dbfile.stat().st_size
        self.start = time.process_time(),time.perf_counter()

    def insert(self, t, p, b, c=None):
        self.db.execute('insert or ignore into buckets(t,p) values (?,?)',(t,p))
        self.db.execute('insert into blocks(t,p,b,h,c) values (?,?,?,?,?)',
                        (t,p,b,sha256(b).digest(),c))
        self.stats[t+'_stored_bytes'] += len(b)
        self.stats['max_record'] = max(self.stats['max_record'], len(b))

    def keys(self,t):
        for (p,) in self.db.execute('select p from buckets where t=? order by id',(t,)):
            yield p

    def read(self,t,p):
        for raw,h,c in self.db.execute(
                'select b,h,c from blocks where t=? and p=? order by id',(t,p)):
            self.stats[t+'_read_bytes'] += len(raw)
            yield validate(raw,h),c

    def __contains__(self,key):
        return self.db.execute('select 1 from uniq where k=?',(encode(key),)).fetchone() is not None

    def add(self,key):
        self.db.execute('insert into uniq(k) values (?)',(encode(key),))

    def begin(self, out, source_hash, time_base, size, clock, link):
        if self.pending is not None or any(a['pts'] >= b['pts'] for a,b in zip(clock,clock[1:])):
            raise ValueError('only fresh task with strictly increasing PTS')
        self.link = link
        self.path = out/'routes.json'
        self.pending = out/'measurements.json.gz.pending'
        self.f = self.pending.open('xb',buffering=1<<20)
        self.m = Writer(self.f,True)
        self.m(encode(dict(source_sha256=source_hash,time_base=time_base,grid_size=list(size)),True)[:-1])
        self.m(b',"comparisons":[')
        self.start = time.process_time(),time.perf_counter()

    def item(self,item):
        if self.i:
            self.m(b',')
        self.m(encode(item,True))
        self.i += 1
        for pane, rows in itertools.chain(item['arms'].items(),[('R0',item.get('R0',{}).get('measurements',()))]):
            root = item['R0']['root'] if pane=='R0' and rows else item['root']
            for k,row in enumerate(rows):
                self.totals[pane] += 1
                route = self.link(row,pane,root,k,item['source_frame_ids'])
                route['pts'] = item['pts']
                raw = encode(route)
                for j,p in enumerate(item['pts']):
                    self.insert('proposal',p,raw,pane if j==0 else None)

    def arm(self,k):
        if k not in self.witnesses:
            self.witnesses[k] = Witnesses(self,k)
        return self.witnesses[k]

    def finish_measurements(self,evol):
        self.m(b'],"evolution":{')
        for j,(k,result) in enumerate(evol.items()):
            self.m((b',' if j else b'')+encode(k)+b':{')
            for i,(field,val) in enumerate(result.items()):
                self.m((b',' if i else b'')+encode(field)+b':')
                if isinstance(val,Sequence):
                    self.m(b'[')
                    for n,b in enumerate(val.raw()):
                        if n:
                            self.m(b',')
                        self.m(b)
                    self.m(b']')
                else:
                    self.m(encode(val,True))
            self.m(b'}')
        self.m(b'}}')
        self.stats['gzip'] = self.m.finish()
        self.f.close()
        self.pending.replace(self.pending.with_suffix(''))

    def append_route(self, write, raw, channel):
        if channel is not None:
            self.db.execute('insert into ix values(?,?,?,?,?)',
                (channel,self.count[channel],write.logical,len(raw),sha256(raw).digest()))
            self.count[channel] += 1
        write(raw)

    def publish(self, header, evol):
        with self.path.with_suffix('.pending').open('xb',buffering=1<<20) as f:
            w = Writer(f)
            w(encode(header)[:-1])
            for kind,name in [('proposal','per_pts'),('spatial','domains_by_pts')]:
                w(b','+encode(name)+b':{')
                for j,p in enumerate(self.keys(kind)):
                    w((b',' if j else b'')+encode(str(p))+b':[')
                    for k,(raw,c) in enumerate(self.read(kind,p)):
                        if k:
                            w(b',')
                        self.append_route(w,raw,c)
                    w(b']')
                w(b'}')
            w(b',"evolution":[')
            for j,row in enumerate(self.evo):
                if j:
                    w(b',')
                self.append_route(w,encode(row),'E')
            w(b']}')
            self.stats['routes'] = w.finish()
        if (self.count['E'] != len(self.evo) or self.count['spatial'] != len(self.domains)
            or any(self.count[k]!=v for k,v in self.totals.items())):
            raise ValueError('incomplete routing')
        self.db.commit()
        self.header = header
        self.path.with_suffix('.pending').replace(self.path)
        self.stop('publish_routes')
        self.finish_measurements(evol)
        self.stop('finish_gzip')

    def close(self):
        if getattr(self,'f',None) and not self.f.closed:
            self.f.close()
        self.db.close()
        self.stats['db_bytes'] = self.dbfile.stat().st_size

def section(src, start, end, new):
    if src.count(start)!=1 or src.count(end)!=1:
        raise ValueError('source mismatch '+start)
    i = src.index(start)
    return src[:i]+new+src[src.index(end,i):]

def construct(fn,src,**extra):
    env = dict(fn.__globals__)
    env.update(extra)
    exec(compile(textwrap.dedent(src), '<uro5-lifecycle>', 'exec'), env)
    return env[fn.__name__]

def join(fn, disk):
    code = section(inspect.getsource(fn),'    endpoint: dict', '    attempts = 0',
        """    endpoint = rows
    rejected = rows.rejected
    joined, extended = seq(disk, rows.arm+'2'), seq(disk, rows.arm+'3')
""")
    return construct(fn,code,seq=Sequence,disk=disk)

def replace_rel(src, disk, mode, change):
    if mode!='retain':
        # No persistent root_cache allowed by paged.build; flush_dirty returns
        # before writing OR clearing dirty in this path. No later reader.
        src = change(src,'        pages.mark(i, j, clock, cache)',
                  '        dirty_by_win[win].clear()\n        pages.mark(i, j, clock, cache)')
    if mode=='dirty':
        return src
    src = change(src,'    pages.plan(by_pair)', '''    disk.begin(out,source_hash,stream["time_base"],size,clock,link_observation)
    pages.plan(by_pair)''')
    src = change(src,'            items.append(item)','            disk.item(item)')
    src = change(src,'                    e_rows[k].extend(arm_obs)',
                 '                    e_rows[k] = disk.arm(k)\n                    e_rows[k].extend(arm_obs)')
    src = change(src,"    pages.save('evolution')","    disk.stop('pairs_and_spill')\n    pages.save('evolution')")
    src = change(src,'    domains: list[dict] = []',"    disk.stop('join')\n    domains = disk.domains")
    src = change(src,'            study = SpatialStudy(fs)', '''            study = SpatialStudy(fs)
            study.arms = dict(B=short((),1), C=domains, E=short((),1))''')
    src = section(src,'            domains.extend(', '            reads.update(study.operations)', '')
    src = section(src,'    domains_by_pts: dict', '    revisions = ',
                  "    disk.stop('spatial_and_spill')\n    evolution_rows = disk.evo\n    seen = disk\n")
    src = section(src,'        "per_pts": dict(proposal_rows),', '    receipt = {',
                 '    }\n    disk.stop("evo_routes")\n    disk.publish(routes_doc,evol)\n')
    src = change(src,'len(items)','disk.i')
    src = section(src,'        "rows": dict(', '        "spatial_records": len(domains),',
        '        "rows": dict(disk.totals),\n')
    return src

@contextmanager
def activate(mode='stream', cap=2<<20):
    """stream: full variant. dirty: only early dirty release. retain: keep dirty, stream results."""
    import paged, measurements
    if mode not in ('stream','dirty','retain') or type(cap)!=int or cap<0:
        raise ValueError('invalid experiment')
    for module,expected in ((paged,PAGED),(measurements,HOST)):
        if sha256(Path(module.__file__).read_bytes()).hexdigest()!=expected:
            raise ValueError('wrong source version')
    stats = Counter()
    with measurements.external_lock, tempfile.TemporaryDirectory(dir=os.environ.get('URO4_SPILL_ROOT')) as folder:
        disk = Disk(folder,stats,cap)
        factory = paged.change(inspect.getsource(paged.build),'    env = dict(fn.__globals__,',
             '''    if expected == REL:
        src = rewrite(src,disk,mode,change)
        extra = dict(extra or {},disk=disk,short=short)
        if mode != "dirty":
            extra["build_evolution"] = join(fn.__globals__["build_evolution"],disk)
    env = dict(fn.__globals__,''')
        build = construct(paged.build,factory,rewrite=replace_rel,mode=mode,disk=disk,short=deque,join=join)
        host = measurements.Measures._measure
        def view(path):
            if path != disk.path or not hasattr(disk,'header'):
                raise ValueError('route binding unavailable')
            return disk.header
        if mode!='dirty':
            body = paged.change(inspect.getsource(host),'load(directory/"routes.json")','view(directory/"routes.json")')
            body = section(body,'            if channel == "E":','            subset, cursor = page(rows, q, k)',
                           '            rows = Reader(disk,channel)\n')
            host = construct(host,body,view=view,Reader=Pages,disk=disk)
        try:
            with patch.object(paged,'build',build), patch.object(measurements.Measures,'_measure',host):
                yield stats
        finally:
            disk.close()
