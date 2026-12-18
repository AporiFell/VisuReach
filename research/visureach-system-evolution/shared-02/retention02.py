"""No lookahead: reserve observed decode work and distribute leftover Gray across time bands."""
from collections import Counter
from adaptive import LRU
from planner import require

class Bands:
    def __init__(self,n,limit,groups=12):
        self.frames=n
        self.limit=limit
        self.known=set()
        self.scan=False
        self.stats=Counter()
        self.peak=0
        self.hot=LRU(limit//4)
        # The confirmed native fallback walks from the source start.
        # Ordinal is a cheap decode-work proxy, not packet duration or a
        # prediction of future requests. All bands receive positive quotas.
        weights=[groups+i for i in range(groups)]
        room=limit-self.hot.limit
        self.bands=[LRU(room*w//sum(weights))for w in weights]
    def band(self,i):
        require(type(i)is int and 0<=i<self.frames,'bad analysis ordinal')
        return self.bands[min(len(self.bands)-1,i*len(self.bands)//self.frames)]
    def __contains__(self,i):
        return i in self.hot or i in self.band(i)
    def __getitem__(self,i):
        if i in self.hot:
            self.stats['protected_hits']+=1
            return self.hot[i]
        zone=self.band(i)
        a=zone[i]
        self.stats['band_hits']+=1
        if not self.scan and i in self.known and self.hot.limit>=a.nbytes+64:
            _,cost=zone.map.pop(i);zone.n-=cost
            self.hot[i]=a
        return a
    def __setitem__(self,i,a):
        zone=self.band(i)
        if i in self.hot or i in self.known and self.hot.limit>=a.nbytes+64:
            if i in zone:
                _,cost=zone.map.pop(i);zone.n-=cost
            target=self.hot
        else:target=zone
        target[i]=a
        self.peak=max(self.peak,self.n)
        require(self.n<=self.limit,'gray payload cap')
    @property
    def n(self):return self.hot.n+sum(b.n for b in self.bands)
    @property
    def evictions(self):return self.hot.evictions+sum(b.evictions for b in self.bands)
    def clear(self):
        self.hot.clear()
        for b in self.bands:b.clear()
        self.known.clear()

def configure(task,policy):
    require(task.shared is not None and not task.shared.cached_scan,'apply before scan')
    obj=task.shared
    if policy=='large':
        obj.gray.limit=768<<20
        return
    if policy=='stock':return
    require(policy=='band','unreviewed policy')
    prior=obj.gray
    g=Bands(len(task.clock),768<<20)
    for i in list(prior.map):
        g.known.add(i)
        g[i]=prior[i]
    prior.clear()
    obj.gray=g
    sched=obj.schedule
    def scheduled(path,size,ids):
        # Only the CURRENT native support iterator declares observed work.
        # This holds at most one ordinal per source frame, separately accounted.
        g.known.update(ids)
        return sched(path,size,ids)
    task.state.task.task.r.read_rasters=scheduled
    scan=obj.scan
    def scan_now():
        g.scan=True
        try:return scan()
        finally:g.scan=False
    obj.scan=scan_now
