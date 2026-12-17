"""Process-isolated URO-06 supervisor and URO-05 joint worker, with opt-in experiments."""
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from hashlib import sha256

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT/'uro-06/run/profile06.py'
EW = '323df669bb806984e18c25b3a75756504d646491'


def bind():
    import chain, measurements, d1_fast, cv2
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    ew = measurements.checkout(os.environ['Q5_EW'], EW, ['p1', 'evidenweft_runtime'])
    from evidenweft_runtime import indexing as ix
    rt = ix.resolve_visureach_runtime(measurements.tree()).resolve()
    if rt != ROOT.parents[1]/'video_observer_offline060':
        raise ValueError('wrong host runtime')
    ix._attach_runtime_paths(rt)
    import resumable
    from if16_research import nominate
    pins = {}
    for root, mod, fn, pin in [(ew, ix, ix.index_full_source, d1_fast.EW_INDEX),
                               (rt, resumable, resumable.scan, d1_fast.SCAN),
                               (rt, nominate, nominate.foreground, d1_fast.NOM)]:
        path = Path(mod.__file__).resolve().relative_to(root)
        d1_fast.verify(fn, pin)
        pins[str(path)] = pin
    if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
        raise RuntimeError('unbudgeted compute')
    return dict(ew=EW, runtime=rt.name, imports=pins, cv_threads=1,
                cv_build=sha256(cv2.getBuildInformation().encode()).hexdigest(),
                affinity=sorted(os.sched_getaffinity(0)))


@contextmanager
def treatment():
    import d1_fast
    from contextlib import ExitStack
    with ExitStack() as stack:
        settings = os.environ.get('U7', '').split()
        if settings:
            if sys.argv[-1] not in ('A', 'C') or os.environ['URO6_D1'] != 'joint':
                raise ValueError('unsupported base')
            if sys.argv[-1] == 'C':
                from common_a import compute
                stack.enter_context(compute())
            from experiment import install
            stats = stack.enter_context(install(settings))
        else:
            stats = stack.enter_context(d1_fast.activate(os.environ['URO6_D1']))
        yield stats


if __name__ == '__main__':
    if not __debug__ or Path(os.environ['URO6_HOME']).resolve() != ROOT/'uro-06' or Path(os.environ['URO5_RESEARCH']).resolve() != ROOT:
        raise RuntimeError('incorrect runner or disabled assertions')
    code = BASE.read_bytes()
    if sha256(code).hexdigest() != 'afbdf85cd61cee4c6367d5c08fd033c254b7d03f96ce14dad0c4ce0c49486389':
        raise ValueError('unreviewed supervisor')
    code = code.decode().replace('stack.enter_context(fast())','stack.enter_context(treatment())')
    code = code.replace('out["d1"]=experiment','out["d1"]=experiment; out["binding"]=binding')
    code = code.replace('samples+=1\n', '''samples+=1
                total["threads_max"]=max(total.get("threads_max",0),sum(x["threads"] for x in procs))
''')
    if sys.argv[1] == '--child':
        binding = bind()
    exec(compile(code, str(BASE), 'exec'), globals())
