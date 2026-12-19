"""Private line protocol. Only the VisuReach host sends the initial source binding."""
from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
HOST = HERE.parents[1]
ROOT = HOST.parent
LIB = ROOT/'research/visureach-system-evolution'
sys.path[:0] = [str(HERE)] + [str(LIB/p) for p in (
    'shared-03','shared-02','uro-03','ddee-02','ddee-01','demand-relationships',
    'uro-07','uro-04/relations','long-video/full','uro-05/agent','uro-05/diagnostics',
    'uro-06/run','uro-06/a','ner-02','uro-08','aks-l-qcsf','shared-01')]
os.environ.update(URO5_RESEARCH=str(LIB), URO6_HOME=str(LIB/'uro-06'),
                  URO4_SPILL_ROOT=os.environ['TMPDIR'], URO5_NATIVE_CALL_TIMERS='0')


def verify_runtime():
    # The old research pin covered the entire historical JS host. This plugin
    # pins the algorithm sources it consumes, independently of the new transport.
    lock = json.loads((HERE/'runtime.json').read_bytes())
    for filename, pin in lock.items():
        if sha256((ROOT/filename).read_bytes()).hexdigest() != pin:
            raise RuntimeError('invalid algorithm installation')
    if not lock or not __debug__:
        raise RuntimeError('missing algorithm pins or disabled checks')


verify_runtime()
from prepare import task_context
import closure
import cv2
import d1_fast
import measurements
from closure import Grant, digest, wire
from planner import require
from worker import EW


@cache
def bind():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    ew = measurements.checkout(os.environ['Q5_EW'], EW, ['p1','evidenweft_runtime'])
    from evidenweft_runtime import indexing as ix
    rt = ix.resolve_visureach_runtime(HOST).resolve()
    require(rt == HOST and Path(ix.__file__).resolve().is_relative_to(ew), 'algorithm binding')
    ix._attach_runtime_paths(rt)
    import resumable
    from if16_research import nominate
    d1_fast.verify(ix.index_full_source, d1_fast.EW_INDEX)
    for mod, fn, pin in [(resumable, resumable.scan, d1_fast.SCAN),
                         (nominate, nominate.foreground, d1_fast.NOM)]:
        require(Path(mod.__file__).resolve().is_relative_to(rt), 'foreign host module')
        d1_fast.verify(fn, pin)
    require(cv2.getNumThreads() == 1 and not cv2.ocl.useOpenCL(), 'unexpected compute')
    return dict(ew=EW, runtime=rt.name)


# One isolated interpreter per task, including all imports of the frozen D1 code.
closure.bind = bind


def query(task, name, args):
    require(type(args) is dict, 'expected object')
    if name == 'retrieve':
        require(set(args) <= {'form'}, 'form')
        root = os.environ.get('Q5_PL')
        if not root:
            return dict(status='DISABLED', evidence='NOT_OBSERVED')
        form = args.get('form', {})
        require(type(form) is dict and len(wire(form)) <= 8192, 'form')
        answer = measurements.retrieve(dict(query=wire(form).decode(), limit=16), root)
        require(answer['advisory_only'] and not answer['candidates'], 'advisory scope')
        return dict(answer, evidence='NOT_OBSERVED')
    if name == 'locate':
        require(set(args) <= {'request'}, 'locator request')
        if 'request' not in args:
            return dict(status='DISABLED', evidence='NOT_OBSERVED', checkpoint='PARTIAL')
        from aks_l import validate
        req = args['request']
        validate(req)
        lo, hi = req['span']
        require(task.pts[0] <= lo < hi <= task.pts[-1]+1, 'locator span')
        proposal, _ = task.locate(req)
        return dict(proposal, evidence='NOT_OBSERVED', checkpoint='PARTIAL')
    require(name == 'observe' and set(args) <=
            {'operation','lo','hi','roi','offset','limit'}, 'unknown measurement')
    op, lo, hi = args['operation'], args['lo'], args['hi']
    start, limit, roi = args.get('offset',0), args.get('limit',24), args.get('roi')
    require(op in ('R0','R1','R3','R4','E','spatial','amr','dacf','full','gap') and
            type(start) is int and 0 <= start < 1000000 and type(limit) is int and
            1 <= limit <= 64 and (roi is None or (op == 'amr' and type(roi) is list and
            len(roi) == 4 and all(type(n) is int for n in roi))), 'measurement parameters')
    answer = task.observe(op, lo, hi, roi=roi)
    data = answer.pop('data')
    result = digest(data)
    if op == 'dacf':
        data = data['edges']
    elif op == 'amr':
        data = data['candidate_pts']
    elif isinstance(data, dict):
        data = list(data.items())
    if not isinstance(data, list):
        data = [data]
    page = data[start:start+limit]
    require(len(wire(page)) <= 2<<20, 'reduce measurement page')
    return dict(answer, data=page, whole_result_sha256=result, total=len(data),
                next_offset=start+len(page) if start+len(page)<len(data) else None)


def request():
    line = sys.stdin.buffer.readline((1<<20)+1)
    require(line.endswith(b'\n') and len(line) <= 1<<20, 'request boundary')
    return json.loads(line)


def respond(value):
    sys.stdout.buffer.write(wire(value)+b'\n')
    sys.stdout.buffer.flush()


def serve():
    job = request()
    grant = Grant(job['id'], job['sha'], 1)
    bind()
    with task_context(Path(job['path']), grant, lambda g: g == grant, job['profile'], HOST) as (t,m,mode):
        respond(dict(meta=t.meta, clock=t.binding, keys=digest(m.key), profile=mode,
                     rows=[[v['pts'], v['seconds'], m.key[i], v['duration']] for i,v in enumerate(t.clock)],
                     events=m.events))
        m.events.clear()
        while True:
            name, args = request()
            if name == 'close':
                break
            t.guard()
            m.guard()
            value = query(t, name, args)
            t.guard()
            m.guard()
            respond(dict(value=value, events=m.events, counters=t.shared.snapshot()))
            m.events.clear()
    respond(dict(closed=t.closed and m.closed))


if __name__ == '__main__':
    serve()
