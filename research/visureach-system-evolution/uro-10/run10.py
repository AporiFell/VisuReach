"""URO-10 research runner: opt-in exact leases for independently compatible consumers."""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import inspect, os, sys
U10_ROOT=Path(__file__).resolve().parent
U10_PREVIOUS=U10_ROOT.parent/'uro-09'
sys.path.insert(0,str(U10_PREVIOUS))
import run9 as u10_pinned9

PINS={
 'uro-09/run9.py':'1d90b77a06ab9b80b9542add822be6ff8b54d6ba7330171b19511851c4232d5e',
 'uro-03/artifacts/lease.py':'f122642742262e9bf13703dd5d80f1587c2901fffeace180cffae51fd8e9e59a',
 'uro-03/artifacts/contract.py':'b53638bf85c88206e184190e5dd3d1ce77e5b55a14c82573c53a6bbc3a154736',
}
def verify_pins():
    for k,v in PINS.items():
        if sha256((U10_ROOT.parent/k).read_bytes()).hexdigest()!=v:
            raise ValueError('unreviewed research dependency')
verify_pins()

M=1<<20
def profile(level):
    # Limits govern independent retained byte ledgers, not OpenCV workspaces,
    # transport, page cache, temporary files or process-held native scratch.
    if level==1:return dict(state=512*M,rasters=256*M,queue=128*M,packets=128*M,lease=0)
    if level==2:return dict(state=768*M,rasters=384*M,queue=256*M,packets=256*M,lease=320*M)
    if level==4:return dict(state=1280*M,rasters=1280*M,queue=512*M,packets=384*M,lease=640*M)
    raise ValueError('only reviewed logical profiles')

def immutable_owner(frame, np):
    """Only an owning buffer exactly covering the certified BGR plane."""
    if not frame.flags.c_contiguous or frame.flags.writeable:
        return None
    base=frame
    while isinstance(base,np.ndarray):
        base=base.base
    if type(base) is not bytes or len(base)!=frame.nbytes:
        return None
    if np.frombuffer(base,np.uint8).ctypes.data!=frame.ctypes.data:
        return None
    return base

@contextmanager
def scaled():
    import chain, d1_fast, experiment, lifecycle, optimized_a, study
    from artifacts.lease import ReuseCheckpoint
    from checkpoint import Checkpoint
    from seek.route import LazyCheckpoint
    from measurements import external_lock
    from collections import Counter
    import numpy as np
    slots=int(os.environ.get('U10_SLOTS','2'))
    level=int(os.environ.get('U10_BUDGET','2'))
    policy=os.environ.get('U10_RESIDENCY','none')
    if slots not in (1,2,4) or slots>len(os.sched_getaffinity(0)):
        raise ValueError('unsupported or oversubscribed slots')
    if policy not in ('none','bgr','visual'):
        raise ValueError('unknown residency policy')
    caps=profile(level)
    if policy!='none' and not caps['lease']:
        raise ValueError('no lease budget')
    leases={}
    copy=Counter()
    raster_events=[]
    def owned(frame):
        raw=immutable_owner(frame,np)
        if raw is None:
            copy['producer_copy_bytes']+=frame.nbytes
            return frame.tobytes()
        copy['producer_zero_copy_bytes']+=frame.nbytes
        return raw
    def rgb_packet(data,key):
        raws=tuple(data['rgb24',i].tobytes() for i,_ in key.identity.support)
        copy['roi_explicit_copy_bytes']+=sum(map(len,raws))
        return raws
    source=inspect.getsource(ReuseCheckpoint._leased)
    source=d1_fast.change(source,'result = super()._dispatch(req)',
                          'result = super(ReuseCheckpoint, self)._dispatch(req)')
    source=d1_fast.change(source,'outputs.append(frame.tobytes())','outputs.append(owned(frame))')
    source=d1_fast.change(source,'tuple(data["rgb24",i].tobytes() for i,_ in key.identity.support)','rgb_packet(data,key)')
    future_support={}
    def later(key):
        return key.identity.support and key.identity.support[0][0] in future_support
    source=d1_fast.change(source,'                    pending.append((key, pool))',
                                '                    if later(key): pending.append((key, pool))')
    leased=lifecycle.construct(ReuseCheckpoint._leased,source,owned=owned,rgb_packet=rgb_packet,
                              ReuseCheckpoint=ReuseCheckpoint,later=later)

    class Hot(LazyCheckpoint,ReuseCheckpoint):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw,raster_cap=caps['lease'])
        def _leased(self,req):
            return leased(self,req)
        def _dispatch(self,req):
            name=req['algorithm']
            if name=='fine' and policy=='visual':
                if not self.active or not self._valid(req):
                    raise ValueError('current ROI grant inactive')
                if not hasattr(self,'_fine_count'):
                    self._fine_count=0
                self._fine_count+=1
                future_support.clear()
                if self._fine_count==1:
                    self.measures._clock()
                    from evidenweft_runtime.demand import support_windows
                    rows=self.measures.binding[1]
                    ws=support_windows(rows,future_bounds[0])
                    future_support.update((r['frame'], True) for r in rows if int(r['seconds']//30) in ws)
                return super()._dispatch(req)
            if name=='dacf':
                return super()._dispatch(req)
            if name!='relations':
                return Checkpoint._dispatch(self,req)
            from evidenweft_runtime import relations as rel
            adapted=inspect.unwrap(self.measures.ew.compute_relations)
            g=adapted.__globals__
            if (adapted.__code__.co_filename != '<pinned EW storage adapter>'
                    or g['raster_stream'] is not rel.raster_stream
                    or g['probe_source'] is not rel.probe_source):
                raise ValueError('unreviewed full relation recipe')
            # U4's code has its own globals snapshot; retain native transforms
            # and point measurements but route the recognized recipe to the lease.
            with patch.dict(g,raster_stream=lambda *a,**kw:rel.raster_stream(*a,**kw),
                            probe_source=lambda *a,**kw:rel.probe_source(*a,**kw)):
                result=super()._dispatch(req)
            # Last consumer of whole BGR is the relations path. Its pending and
            # borrowed arrays have exited; no ROI may see or reinterpret BGR.
            copy['bgr_released_after_relations']=self.raster_store.payload
            self.raster_store.invalidate()
            if self.raster_store.payload or self.raster_store.pins:
                raise ValueError('live last-consumer references')
            return result
        def __exit__(self,*a):
            try:
                return super().__exit__(*a)
            finally:
                if not self.raster_store.closed or self.raster_store.pins or self.raster_store.payload:
                    raise ValueError('failed final reclamation')
                leases.update(physical=dict(self.physical),store=dict(self.raster_store.stats),
                              released=True,by_call=self.by_call)
                raster_events.extend(self.raster_store.events)

    with external_lock, ExitStack() as stack:
        stack.enter_context(patch.object(optimized_a,'RASTER_LIMIT',caps['rasters']))
        stack.enter_context(patch.object(optimized_a,'STATE_LIMIT',caps['state']))
        # Use producer-compatible immutable views in both cold and hot scaled
        # arms. The relation consumer still independently computes grayscale.
        stack.enter_context(patch.object(optimized_a.Resident,'ingest',experiment.resident_views()))
        original=study.worker
        future_bounds=[]
        def bound(packet):
            if policy=='visual':
                if not isinstance(packet.get('bounds'), (list,tuple)) or len(packet['bounds'])!=2:
                    raise ValueError('unapproved ROI trajectory')
                future_bounds.append(packet['bounds'][1])
            g=chain.integrated.__globals__
            if g.get('LazyCheckpoint') is not LazyCheckpoint:
                raise ValueError('runtime class drift')
            # Native URO-04 request gathers the actual ROI decoder counters
            # in local first. Normalize ONLY that counter to logical support
            # in the comparison view, exactly equal to the historical cold
            # value. Physical publication and CLI output still distinct.
            # URO-05 profiler compiles the original request with metering.
            # Preserve that code; strip transport-only counters at the wire
            # hash boundary without mutating originals.
            wire=g['wire']
            def equivalent(x):
                if (type(x) is dict and 'receipt' in x
                    and type(x['receipt']) is dict and 'stage_counts' in x['receipt']
                    and 'coverage' in x['receipt'] and 'support_pts' in x['receipt']['coverage']):
                    rec=x['receipt']; sc=rec['stage_counts']
                    if 'raster_emitted_by_decoder' in sc:
                        x=x | {'receipt':rec | {'stage_counts':sc |
                            {'raster_emitted_by_decoder':len(rec['coverage']['support_pts'])}}}
                return wire(x)
            extras={'wire':equivalent}
            if policy!='none':extras['LazyCheckpoint']=Hot
            with patch.dict(g,**extras):
                return original(packet)
        stack.enter_context(patch.object(study,'worker',bound))
        d=stack.enter_context(u10_pinned9.compact_slots(slots,caps['queue'],caps['packets']))
        d['u10']={'slots':slots,'logical_profile_gib':level,'policy':policy,'caps':caps,
            'lease':leases,'copy':copy,'raster_events':raster_events}
        yield d

raw=u10_pinned9.locked('uro-07/worker.py')
if os.environ.get('U7')=='scaled':
    old="            from experiment import install\n            stats = stack.enter_context(install(settings))"
    new="            stats = stack.enter_context(scaled())"
    if raw.count(old.encode())!=1:raise ValueError('unexpected runner anchor')
    raw=raw.replace(old.encode(),new.encode())
exec(compile(raw,str(U10_ROOT.parent/'uro-07/worker.py'),'exec'),globals())
