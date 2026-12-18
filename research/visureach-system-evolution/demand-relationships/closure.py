"""Single-grant demand experiment. All state is task-local and ephemeral."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import file_digest, sha256
import inspect
import json
import subprocess
from pathlib import Path

from worker import bind, EW
from demand import Query, project

REL = '96589bd4a006d676099cfb02ed7fd8100b72d795c76937ca337e4540bd7f381f'
VERSION = 'root-observations-v1'
PANES = ('R3','R4')


def wire(x):
    return json.dumps(x,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def digest(x):
    return sha256(wire(x)).hexdigest()


@dataclass(frozen=True)
class Grant:
    task: str
    source: str
    epoch: int
    authorized: bool = True


@dataclass(frozen=True)
class Target:
    query: Query
    scope: str = 'full-image-plane'
    observations: tuple = ('ordered-measurements',)
    recipe: str = 'scale'
    revision: str = EW


def graph(clock, modes, q):
    """Choose possible links before any measurement. Keep every competing third."""
    def intersects(edge):
        i,j=edge
        return clock[i]['pts']<=q.end_pts and clock[j]['pts']>=q.start_pts
    if q.channel!='E':
        return {k for k,v in modes.items() if intersects(k) and
                (q.channel!='R0' or 'near' in v)}, set(), None
    next_edges=defaultdict(list)
    for (i,j),v in sorted(modes.items()):
        if not set(v)&{'near','long'}:
            continue
        if (i>=j or int(clock[i]['seconds']//30)!=int(clock[j]['seconds']//30)):
            return set(),set(),'unproven planner boundary'
        next_edges[i].append((i,j))
    roots,competition=set(),set()
    for i,first in next_edges.items():
        if clock[i]['pts']>q.end_pts:
            continue
        for left in first:
            for right in next_edges.get(left[1],()):
                thirds=next_edges.get(right[1],())
                if clock[right[1]]['pts']>=q.start_pts:
                    roots.update((left,right))
                # A successful third before the lower bound can suppress a
                # later intersecting extension. Include it even if invisible.
                if any(clock[k]['pts']>=q.start_pts for _,k in thirds):
                    roots.update((left,right,*thirds))
                    competition.update(thirds)
    return roots,competition,None


def kernel(r):
    """Take the pinned native per-root loop, including witness construction."""
    if sha256(Path(r.__file__).read_bytes()).hexdigest()!=REL:
        raise ValueError('EW byte mismatch')
    from local_observation import fit, correspond
    src=inspect.getsource(r.compute_relations)
    src=src[src.index('    params = Parameters()'):src.index('    for win, dirty in dirty_by_win.items():')]
    tail='        if scoped:\n            item["arms"]'
    if src.count(tail)!=1:
        raise ValueError('unreviewed root loop')
    src=src[:src.index(tail)]+'''        save((i,j),observations if witness_arms else item)
        dirty_by_win[win].clear()
'''
    head='def calculate(clock,points,by_pair,grays,pane,save):\n'
    setup='''    scoped = True
    enabled_set = {pane}
    guarded_box = active_cache_root = None
    work_grays = grays
    emit = set(by_pair) if pane!='E' else set()
    evolution_pairs = set(by_pair) if pane=='E' else set()
    evolution_arms = {'R3','R4'}
'''
    g=dict(vars(r),fit=fit,correspond=correspond)
    exec(compile(head+setup+src,'<pinned demand roots>','exec'),g)
    return g['calculate']


def join(r, ordered):
    by_arm={k:[] for k in PANES}
    for row in ordered:
        for pane in PANES:
            by_arm[pane].extend(row[pane])
    return {k:r.build_evolution(v) for k,v in by_arm.items() if v}


class Task:
    """Serialized requests only. A cancelled grant cannot be restarted in place."""
    def __init__(self,path,source,clock,grant,full,limit=128<<20):
        self.binding=bind()
        from evidenweft_runtime import relations as r
        self.r=r
        self.calculate=kernel(r)
        self.path=Path(path)
        self.source,self.clock=json.loads(wire([source,clock]))
        if (not grant.authorized or not grant.task or grant.source!=source['sha256']
                or r.probe_source(self.path)!=(source,clock)):
            raise ValueError('invalid clock, grant or media')
        streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v',
            '-show_entries','stream=index:stream_side_data=rotation','-of','json',self.path]))['streams']
        if (len(streams)!=1 or streams[0]['index']!=0 or
                any(d.get('rotation') for d in streams[0].get('side_data_list',[]))):
            raise ValueError('requires a single unrotated stream zero')
        self.full=full
        self.grant=grant
        self.limit=limit
        self.points=[r.frame_id(grant.source,row['frame'],row['pts'],source['time_base']) for row in clock]
        self.modes=defaultdict(list)
        for name,entries in r.comparison_plan(clock,'scale').items():
            for key in entries:
                self.modes[key].append(name)
        self.state={}
        self.closed=False
        self.bytes=0
        self.epoch=0
        self.clock_id=digest([source,clock])
        self.base=digest([self.clock_id,0,EW,REL,VERSION,self.binding,'scale',grant.task,grant.epoch])

    def cancel(self):
        self.state.clear()
        self.bytes=0
        self.closed=True

    def evaluate(self,target,grant,*,interrupt=lambda:False):
        q=target.query
        def check():
            if self.closed or interrupt():
                self.cancel()
                raise InterruptedError('task cancelled')
        check()
        if (grant!=self.grant or not grant.authorized or target.revision!=EW or target.recipe!='scale'
                or (q.source_sha256,q.stream,q.time_base)!=(grant.source,0,self.source['time_base'])
                or type(q.stream)!=int or self.clock_id!=digest([self.source,self.clock])):
            self.cancel()
            raise ValueError('binding invalidated')
        with self.path.open('rb') as f:
            if file_digest(f,'sha256').hexdigest()!=grant.source:
                self.cancel()
                raise ValueError('source changed')
        if (target.scope!='full-image-plane' or target.observations!=('ordered-measurements',)
                or q.channel not in ('R0','R1','R3','R4','E')):
            return None,dict(status='UNKNOWN',reason='unbound object or unsupported observation')
        if (type(q.start_pts)!=int or type(q.end_pts)!=int or
                not self.clock[0]['pts']<=q.start_pts<=q.end_pts<=self.clock[-1]['pts']):
            raise ValueError('invalid or out-of-range closed interval')
        roots,competition,reason=graph(self.clock,self.modes,q)
        if reason:
            check()
            output=project(self.full(),q)
            check()
            return output,dict(status='FULL_FALLBACK',reason=reason,evidence='NOT_OBSERVED',
                               outside='NOT_COMPUTED')
        def key(edge):
            return self.base,q.channel,target.scope,target.observations,edge
        missing=sorted(e for e in roots if key(e) not in self.state)
        def support(edges):
            return sorted({k for i,j in edges for k in (range(i,j+1) if q.channel=='E' else (i,j))})
        ordinals=support(missing)
        src=self.source
        size=320,max(8,round(320*src['height']/src['width']))
        import cv2
        if cv2.getNumThreads()!=1 or cv2.ocl.useOpenCL():
            self.cancel()
            raise ValueError('recipe changed')
        rasters,emitted=self.r.read_rasters(self.path,size,ordinals)
        gray={i:cv2.cvtColor(b,cv2.COLOR_BGR2GRAY) for i,b in rasters.items()}
        pending={}
        used=0
        def save(edge,value):
            nonlocal used
            check()
            if q.channel!='E':
                value=project(dict(comparisons=[value]),q)[0]
            raw=wire(value)
            used+=len(raw)
            if self.bytes+used>self.limit:
                raise MemoryError('measurement state budget')
            pending[key(edge)]=(raw,sha256(raw).digest(),self.epoch+1)
        self.calculate(self.clock,self.points,{e:self.modes[e] for e in missing},gray,q.channel,save)
        check()
        if len(pending)!=len(missing):
            raise RuntimeError('incomplete expansion')
        def record(edge):
            k=key(edge)
            raw,h,created=pending[k] if k in pending else self.state[k]
            if sha256(raw).digest()!=h:
                self.cancel()
                raise ValueError('modified measurement')
            return json.loads(raw)
        rows=[record(e) for e in sorted(roots)]
        if q.channel=='E':
            rows=project(dict(evolution=join(self.r,rows)),q)
        check()
        if q.channel=='E':
            findings=len(rows)
        elif q.channel=='R0':
            findings=sum(len(x[-1]['measurements']) for x in rows)
        else:
            findings=sum(len(x[-1]) for x in rows)
        self.state.update(pending)
        self.bytes+=used
        self.epoch+=1
        stats=dict(status='MEASURED' if findings else 'NOT_FOUND',findings=findings,outside='NOT_COMPUTED',
                   evidence='NOT_OBSERVED',version=VERSION,round=self.epoch,provenance=self.base,
                   roots=sorted(roots),competition=sorted(competition),new=missing,
                   reused=len(roots)-len(missing),support=support(roots),emitted=emitted,
                   retained=len(rasters),state_bytes=self.bytes,entries=len(self.state),
                   origin_rounds=[self.state[key(e)][2] for e in sorted(roots)])
        return rows,stats
