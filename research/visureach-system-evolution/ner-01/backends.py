"""Request-local ordered endpoint retrieval; no independence or evidence claim."""
from collections import defaultdict
import ctypes as ct
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import time

MAX_ROWS, MAX_HITS = 50_000, 1_000_000
Q = ("SELECT q.i,w.id FROM q JOIN w ON w.p=q.p "
     "ORDER BY q.i,w.id LIMIT ?")
CREATE = """
CREATE TABLE w(p INTEGER NOT NULL,id INTEGER NOT NULL, PRIMARY KEY(p,id)) WITHOUT ROWID;
CREATE TEMP TABLE q(i INTEGER PRIMARY KEY,p INTEGER NOT NULL);
"""
I64 = ct.c_int64
P64 = ct.POINTER(I64)
LO, HI = -(1<<63), (1<<63)-1


def prepare(rows):
    if len(rows) > MAX_ROWS:
        raise ValueError("row cap")
    binding=rows[0]["binding"] if rows else None
    if rows and (type(binding) is not tuple or len(binding)!=5 or
                 any(type(x) is not str or not x for x in binding[:3]+binding[4:]) or
                 type(binding[3]) is not tuple or len(binding[3])!=2 or
                 any(type(x) is not int or not 0 < x <= HI for x in binding[3])):
        raise ValueError("invalid source/revision/stream/timebase/arm binding")
    starts, ordinals, query_keys, seen = [], [], [], set()
    for i, row in enumerate(rows):
        if row["binding"] != binding:
            raise ValueError("mixed task/source/revision/stream/timebase/arm")
        a, b = row["pts"]
        if (type(a) is not int or type(b) is not int or not LO <= a < b <= HI
            or type(row["witnessed"]) is not bool):
            raise ValueError("unsupported clock or witness")
        if row["witnessed"]:
            starts.append(a)
            ordinals.append(i)
            if b not in seen:
                seen.add(b)
                query_keys.append(b)
    return starts, ordinals, query_keys


def ticks():
    return time.perf_counter_ns(), time.process_time_ns()


class Measure:
    def __init__(self):
        self.prev = ticks()
        self.parts = {}

    def mark(self, phase):
        now = ticks()
        self.parts[phase] = [b-a for a, b in zip(self.prev, now, strict=True)]
        self.prev = now


def endpoints(rows, arm, *, cap=MAX_HITS, db_name=":memory:", native=None, profile=None):
    # One source/revision/stream/timebase/arm per bound plan; do not call on mixed inputs.
    if type(cap) is not int or not 0 <= cap <= MAX_HITS:
        raise ValueError("unsupported output cap")
    m = profile or Measure()
    src, ids, keys = prepare(rows)
    m.mark("prepare")
    if arm == "dict":
        index = defaultdict(list)
        for p, i in zip(src, ids, strict=True):
            index[p].append(i)
        if sum(len(index.get(p, ())) for p in keys) > cap:
            raise MemoryError("result cap")
        refs = {p: index.get(p, ()) for p in keys}
        m.mark("index_query_order")
        detail = {}
    elif arm == "sql":
        with closing(sqlite3.connect(db_name)) as db:
            db.executescript(CREATE)
            db.executemany("INSERT INTO w VALUES (?,?)", zip(src, ids))
            db.executemany("INSERT INTO q VALUES (?,?)", enumerate(keys))
            db.commit()
            m.mark("index_load_commit")
            plan = [r[3] for r in db.execute("EXPLAIN QUERY PLAN "+Q,(cap+1,))]
            refs = {p: [] for p in keys}
            n = 0
            for q, i in db.execute(Q,(cap+1,)):
                n += 1
                if n > cap:
                    raise MemoryError("result cap")
                refs[keys[q]].append(i)
            detail = {"explain":plan,
                      "db_bytes_allocated":db.execute("PRAGMA page_count").fetchone()[0] *
                                            db.execute("PRAGMA page_size").fetchone()[0]}
            m.mark("sql_query_decode")
        m.mark("close")
    elif arm == "native":
        inputs = [(I64 * len(a))(*a) for a in (src,ids,keys)]
        offsets=(I64 * (len(keys)+1))()
        # Each start can match at most one deduplicated query key.
        # Preserve cap semantics without reserving worst-case bytes for a tiny batch.
        slots=min(cap,len(ids))
        out=(I64 * slots)()
        m.mark("ffi_input_pack_output_alloc")
        rc = native(inputs[0], inputs[1], len(ids), inputs[2], len(keys), offsets, out, slots)
        m.mark("ffi_batch")
        if rc == -2:
            raise MemoryError("result cap")
        if rc != 0:
            raise ValueError("native failed: "+str(rc))
        if offsets[0] != 0 or not 0 <= offsets[-1] <= slots:
            raise ValueError("invalid producer")
        refs={k:out[offsets[i]:offsets[i+1]] for i,k in enumerate(keys)}
        m.mark("ffi_output_unpack")
        detail={"ffi_bytes_in":sum(ct.sizeof(x) for x in inputs), "ffi_bytes_out":8*(offsets[-1]+len(offsets)),
                "ffi_writable_reserved_bytes":ct.sizeof(out)+ct.sizeof(offsets)}
    else:
        raise ValueError("arm")
    # Uniform checks for immutable request-relative ordinals.
    result={}
    for k, group in refs.items():
        prev=-1
        bucket=[]
        for ident in group:
            if not (prev<ident<len(rows) and rows[ident]["pts"][0]==k and rows[ident]["witnessed"]):
                raise ValueError("invalid candidate ordinal/order/endpoint")
            bucket.append(rows[ident])
            prev=ident
        result[k]=bucket
    m.mark("return_rebind")
    return result, detail


def load_native(so):
    fn=ct.CDLL(str(so)).endpoint_join
    fn.argtypes=[P64,P64,I64,P64,I64,P64,P64,I64]
    fn.restype=ct.c_int
    return fn


def link_e(stock):
    """Use exact pinned EW E evaluator, replace only the endpoint data source."""
    import inspect
    code=inspect.getsource(stock)
    a="    endpoint: dict[int, list[dict]] = defaultdict(list)"
    b="    joined, extended = [], []"
    if code.count(a)!=1 or code.count(b)!=1:
        raise ValueError("unexpected frozen E body")
    patched=(code[:code.index(a)].replace("(rows: list[dict])","(rows: list[dict], endpoint)")
             +'    rejected = sum(not obs["witnessed"] for obs in rows)\n'+code[code.index(b):])
    ns=vars(inspect.getmodule(stock)).copy()
    exec(compile(patched,"<exact-E-loop-research>","exec"),ns)
    return ns[stock.__name__]


def load_ew(ew):
    import subprocess, sys
    ew=ew.resolve()
    rev=subprocess.check_output(["git","-C",ew,"rev-parse","HEAD"],text=True).strip()
    dg=hashlib.sha256((ew/"evidenweft_runtime"/"relations.py").read_bytes()).hexdigest()
    if (rev!="323df669bb806984e18c25b3a75756504d646491"
        or dg!="96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f"
        or subprocess.check_output(["git","-C",ew,"status","--porcelain","--untracked-files=no"])):
        raise ValueError("need clean frozen EW")
    sys.path.insert(0,str(ew))
    from evidenweft_runtime import relations
    if Path(relations.__file__).resolve()!=ew/"evidenweft_runtime"/"relations.py":
        raise ValueError("wrong import")
    return relations.build_evolution
