"""URO-09 harness; production and frozen research modules remain unmodified."""
from hashlib import sha256
from pathlib import Path
from contextlib import contextmanager, ExitStack
from unittest.mock import patch
import inspect, os, sys

U9_HOME = Path(__file__).resolve().parent
U9_OLD = U9_HOME.parent / 'uro-08'
sys.path.insert(0,str(U9_OLD))
U9_PINS = {
    'uro-07/worker.py':'31e84e8a6d9824e007a61dcf9cfcfcf1fd2d1feb651200a2577bcd917d5503be',
    'uro-07/windows.py':'3cd9b3011695e7be42fadf9f102d3d1d66421097779925d835e074e01de6e95e',
    'uro-08/packet8.py':'fea24b33a34faa253fdec67c959bc649dc2d2c2826599c2c1c3ae6f091e78c55',
    'uro-06/a/d1_ordered.py':'573f139e7620416660648e78d7fa68c1ddec27afc301ac4f92898f48111f3edf',
}

def locked(name):
    b=(U9_HOME.parent/name).read_bytes()
    if sha256(b).hexdigest()!=U9_PINS[name]:
        raise ValueError('unverified prior research code '+name)
    return b

def compact_slots(slots,rgb_limit,result_limit):
    """Extend only the fixed slot ceiling. Same aggregate byte ledgers across arms."""
    import d1_fast, packet8, windows
    locked('uro-08/packet8.py')
    raw=locked('uro-07/windows.py').decode()
    raw=d1_fast.change(raw,'workers not in (1,2)','workers not in (1,2,4)')
    # Preserve exact native acquisition, writer, handoff and U8 local projection.
    ordered=inspect.getsource(windows.ordered)
    ordered=d1_fast.change(ordered,"    ns=dict(ThreadPoolExecutor=Pool,queue=queue)", """    src=d1_fast.change(src,'workers not in (1,2)','workers not in (1,2,4)')
    src=d1_fast.change(src,'native,consume = split_nomination(nominate)',
                            'native,consume = private_split(nominate)')
    src=d1_fast.change(src,'return frames,result,tls.data','return None,result,tls.data')
    ns=dict(ThreadPoolExecutor=Pool,queue=queue,private_split=private_split)""")
    at=raw.index('@contextmanager\ndef ordered(')
    namespace=dict(private_split=packet8.split)
    exec(compile(raw[:at]+ordered,'<pinned U9 queue>','exec'),namespace)
    return namespace['ordered'](slots,rgb_limit,result_limit)

@contextmanager
def frontier(settings):
    import chain, study, optimized_a
    from artifacts.lease import ReuseCheckpoint
    from checkpoint import Checkpoint
    from seek.route import LazyCheckpoint
    from measurements import external_lock
    options=settings.split()
    if options not in (['frontier'],['frontier','hot']):
        raise ValueError('ambiguous treatment')
    slots=int(os.environ.get('U9_SLOTS','1'))
    limit=int(os.environ.get('U9_LOGICAL_GIB','1'))
    if slots not in (1,2,4) or limit not in (1,2,4):
        raise ValueError('unsupported slot/ceiling')
    if slots>len(os.sched_getaffinity(0)):
        raise ValueError('slot oversubscription')
    hot=options[-1]=='hot'
    if hot and limit==1:
        raise ValueError('no additional logical budget for a hot raster')
    with external_lock, ExitStack() as stack:
        stack.enter_context(patch.object(optimized_a,'RASTER_LIMIT',256<<20))
        stack.enter_context(patch.object(optimized_a,'STATE_LIMIT',512<<20))
        # U6 A comes from the outer U6 supervisor. Charge envelopes total up to 1 GiB without hot BGR.
        # Fixed across all slots: 128 MiB staged raw RGB, 128 MiB projected completions.
        # U6 raster/state maxima are independent; aggregate charged estimate tabulated,
        # never interpreted as RSS/PSS/OS cap.
        # Hard local active source/artifact safety is inherited from the URO3 lease.
        stats={}
        class Hot(LazyCheckpoint,ReuseCheckpoint):
            def __init__(self,*a,**kw):
                super().__init__(*a,**kw,raster_cap=(128 if limit==2 else 384)<<20)
            def _dispatch(self,req):
                if req['algorithm'] not in ('dacf','relations'):
                    return Checkpoint._dispatch(self,req)
                if req['algorithm']=='dacf':
                    return super()._dispatch(req)
                # U4 constructs a private globals snapshot before dispatch.
                # Forward only its original probe/raster functions through the
                # active URO3 permission/identity lease. No recipe changes.
                from evidenweft_runtime import relations as rel
                adapted=inspect.unwrap(self.measures.ew.compute_relations)
                g=adapted.__globals__
                if (adapted.__code__.co_filename != '<pinned EW storage adapter>'
                        or g['raster_stream'] is not rel.raster_stream
                        or g['probe_source'] is not rel.probe_source):
                    raise ValueError('unreviewed full relations recipe')
                with patch.dict(g,raster_stream=lambda *a,**kw:rel.raster_stream(*a,**kw),
                                probe_source=lambda *a,**kw:rel.probe_source(*a,**kw)):
                    return super()._dispatch(req)
            def __exit__(self,*a):
                try:
                    return super().__exit__(*a)
                finally:
                    assert self.raster_store.closed and not self.raster_store.pins and not self.raster_store.payload
                    stats.update(self.physical)
        if hot:
            original=study.worker
            def bound(packet):
                g=chain.integrated.__globals__
                if g.get('LazyCheckpoint') is not LazyCheckpoint:
                    raise ValueError('runtime class drift')
                with patch.dict(g,LazyCheckpoint=Hot):
                    return original(packet)
            stack.enter_context(patch.object(study,'worker',bound))
        d=stack.enter_context(compact_slots(slots,128<<20,128<<20))
        d['frontier']={'slots':slots,'ceiling_gib':limit,'ceiling_is_hard':False,'hot':hot,'raster':stats}
        yield d

raw=locked('uro-07/worker.py')
if os.environ.get('U7','').startswith('frontier'):
    old="            from experiment import install\n            stats = stack.enter_context(install(settings))"
    new="            stats = stack.enter_context(frontier(os.environ['U7']))"
    if raw.count(old.encode())!=1:raise ValueError('unexpected adapter anchor')
    raw=raw.replace(old.encode(),new.encode())
exec(compile(raw,str(U9_HOME.parent/'uro-07/worker.py'),'exec'),globals())
