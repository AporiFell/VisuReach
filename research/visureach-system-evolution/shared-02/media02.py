"""Host-only unified same-source task clock and native 0.6 evidence adapter."""
from contextlib import contextmanager, ExitStack
from fractions import Fraction
from hashlib import sha256
import json, math, shutil, subprocess, time
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from adaptive import ClockLease, seal
from planner import require
from seek import route
from seek.lease import ARGS, stamp
import session as shared_session

HERE=Path(__file__).resolve().parent
REL_HASH='96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f'
CLOCK_LIMIT=32<<20

def ident(path):
    s=path.stat()
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns

class Media:
    """Never accept a clock, source path, file handle, or grant from an MCP caller."""
    def __init__(self,path,grant,authorize):
        self.path=Path(path).resolve(strict=True)
        self.grant=grant;self.authorize=authorize
        self.identity=ident(self.path)
        self.probe=Path(shutil.which('ffprobe')).resolve(strict=True)
        self.version=stamp(self.probe)
        self.raw=self.clock=self.meta=None
        self.raw_sha=None
        self.events=[]
        self.closed=False
    def guard(self,content=False):
        require(not self.closed and self.grant.authorized and bool(self.grant.task)
                and self.authorize(self.grant) is True and ident(self.path)==self.identity
                and stamp(self.probe)==self.version, 'media authorization or revision changed')
        if content:
            t=time.monotonic()
            require(seal(self.path)==self.grant.source and ident(self.path)==self.identity,
                    'media bytes changed')
            self.events.append(dict(kind='host_identity',wall=time.monotonic()-t))
    def attach(self, rel, path, expected):
        self.guard()
        require(self.raw is None and Path(path)==self.path and expected==self.grant.source
                and seal(rel.__file__)==REL_HASH, 'foreign media planner')
        t=time.monotonic()
        with subprocess.Popen([str(self.probe),*ARGS,str(self.path)],stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as p:
            # Isolated worker enforces wall/RSS deadlines. Kill on overrun of the
            # publication buffer. Read only an authorized immutable local source.
            raw=p.stdout.read(CLOCK_LIMIT+1)
            if len(raw)>CLOCK_LIMIT:
                p.kill();p.wait();raise ValueError('complete clock exceeds publication budget')
            require(p.wait()==0,'native FFprobe failure')
        self.events.append(dict(kind='unified_ffprobe',wall=time.monotonic()-t,raw_bytes=len(raw)))
        self.guard(content=True)
        d=json.loads(raw)
        s,=d['streams']
        fs=d['frames']
        require(s['index']==0 and 0<Fraction(s['time_base']) and fs and
                not any(x.get('rotation') for x in s.get('side_data_list',[])),'unsupported stream')
        t=time.monotonic()
        clock=[];key=[];last=-1
        for i,f in enumerate(fs):
            pts=f['pts'];sec=float(f['pts_time']);dur=float(f.get('duration_time') or f.get('pkt_duration_time') or 0)
            require(type(pts)is int and abs(pts)<2**53 and math.isfinite(sec) and math.isfinite(dur)
                    and dur>=0 and (not clock or (pts>clock[-1]['pts'] and sec>clock[-1]['seconds']))
                    and (f['width'],f['height'])==(s['width'],s['height'])
                    and type(f['key_frame']) is int and f['key_frame'] in (0,1), 'invalid clock row')
            clock.append(dict(frame=i,pts=pts,seconds=sec,duration=dur))
            if f['key_frame']:last=i
            key.append(last)
        require(last>=0 and clock[-1]['duration']>0,'missing key timing or last duration')
        self.key=tuple(key)
        self.raw=raw;self.raw_sha=sha256(raw).hexdigest();self.clock=clock
        self.meta=dict(width=s['width'],height=s['height'],time_base=s['time_base'],
            sha256=expected,start=clock[0]['seconds'],end=clock[-1]['seconds']+clock[-1]['duration'],
            source_frame_count=len(clock))
        self.events.append(dict(kind='clock_projection',wall=time.monotonic()-t,
                                frames=len(clock),keys=sum(f['key_frame']for f in fs)))
        # Preserve the exact DDEE lease class and its use() revocation checks;
        # only the probe producer has changed.
        return ClockLease(SimpleNamespace(probe_source=lambda p:(self.meta,self.clock)), self.path,expected)
    def close(self):
        self.closed=True
        self.raw=self.clock=self.meta=self.key=None

class CurrentPlan:
    """Only current authorized addresses; no evidence is created by this plan."""
    def __init__(self,cp,media,ids):
        self.cp=cp;self.media=media;self.ids=tuple(ids)
        self.metrics={}
    def ready(self,req):
        m=self.media
        m.guard()
        require(self.cp.active and self.cp._valid(req) and self.cp.path==m.path
                and self.cp.grant['source']==m.grant.source
                and self.cp.grant['scope']=='whole:stream0:v1'
                and m.raw is not None,'inactive original request')
    def __call__(self,req):
        self.ready(req)
        require(req['limit']==len(self.ids) and json.loads(req['query'])=={'method':'predeclared'}
                and len(set(self.ids))==len(self.ids) and all(type(i)is int and 0<=i<len(self.media.clock)for i in self.ids),
                'wrong original address request')
        return dict(status='UNKNOWN',stream=0,time_base=self.media.meta['time_base'],planned_only=True,
            candidates=[dict(id=str(i),ordinal=i,pts=self.media.clock[i]['pts'],selected=True)for i in self.ids])
    def transfer(self,folder,req):
        self.ready(req)
        m=self.media;m.guard(content=True)
        require(Path(shutil.which('ffmpeg')).resolve().with_name('ffprobe').resolve()==m.probe,
                'native and canonical FFprobe recipes differ')
        t=time.monotonic()
        with (folder/'exact-clock.json').open('xb') as f:f.write(m.raw)
        self.ready(req)
        m.events.append(dict(kind='clock_handoff',wall=time.monotonic()-t,bytes=len(m.raw)))
        return m.raw_sha

@contextmanager
def bind_analysis(path,grant,authorize,lane,clock=True,**kw):
    m=Media(path,grant,authorize) if clock else None
    with ExitStack() as stack:
        if m:
            stack.callback(m.close)
            # Keep the scoped patch during construction only, not while
            # answering queries or yielding a task.
            with patch.object(shared_session,'ClockLease',m.attach):
                task=stack.enter_context(shared_session.session(path,grant,authorize,lane,**kw))
            require(task.meta==m.meta and task.clock==m.clock,'DDEE clock projection mismatch')
        else:task=stack.enter_context(shared_session.session(path,grant,authorize,lane,**kw))
        yield task,m

def proof_bound(path,task,media):
    from chain import LazyCheckpoint
    from proof import proof_natural
    import chain
    class CanonicalCheckpoint(LazyCheckpoint):
        def __init__(self,p,grant,*,addresses,**kw):
            task.guard()
            require(grant['source']==media.grant.source,'foreign proof request')
            g=dict(grant,task_id=media.grant.task)
            kw.update(share=True,key_hint=False,authorize=lambda _:media.authorize(media.grant) is True)
            super().__init__(p,g,addresses=None,**kw)
            self.plan=CurrentPlan(self,media,addresses)
            self.replacements['grid']=(self.plan,dict(samples=0,features=0),'Current authorized original addresses; not evidence')
    task.guard()
    with patch.object(chain,'LazyCheckpoint',CanonicalCheckpoint):
        q=proof_natural(path,task.meta,task.clock)
    task.guard()
    return q
