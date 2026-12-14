"""Closed-boundary compatibility on a complete, single-stream exact clock."""
from dataclasses import dataclass, asdict
from fractions import Fraction as F
from lab import require


@dataclass(frozen=True)
class Point:
    revision: str
    stream: int
    segment: int
    sequence: int
    pts: int
    base: F

    def __post_init__(self):
        require(bool(self.revision) and all(type(x) is int and x>=0 for x in
                (self.stream,self.segment,self.sequence)) and type(self.pts) is int, 'unknown_point')
        require(type(self.base) is F and self.base>0,'time_base')

    def record(self):
        return {**asdict(self),'base':f'{self.base.numerator}/{self.base.denominator}'}


def coverage(point, raw_ticks, estimate=None):
    require(raw_ticks is None or (type(raw_ticks) is int and raw_ticks>0),'duration')
    require(estimate is None or (type(estimate) is F and estimate>0),'estimate')
    start=point.pts*point.base
    return dict(point=point.record(),observed_ticks=raw_ticks,
                observed_span='UNKNOWN' if raw_ticks is None else [str(start),str(start+raw_ticks*point.base)],
                estimated_seconds=None if estimate is None else str(estimate),
                internal_end=None if estimate is None else str(start+estimate))


def mapped(domain,tick,base,anchor,verified):
    require(domain=='local','already_source')
    require(type(tick) is int and type(base) is F and base>0 and verified and
            anchor is not None and type(anchor[0]) is int and type(anchor[1]) is F,'no_anchor')
    return 'source',anchor[1]+(tick-anchor[0])*base


def half_open(clock,lo,hi):
    require(type(lo) is F and type(hi) is F and lo<=hi,'bounds')
    return [p for p in clock if lo<=p.pts*p.base<hi]


def adapt(clock, wanted, fetch):
    require(len({(p.revision,p.stream,p.segment,p.base) for p in clock})==1,'domain')
    require([p.sequence for p in clock]==list(range(len(clock))) and
            all(a.pts<b.pts for a,b in zip(clock,clock[1:])),'legacy_clock')
    groups=[]
    for p in wanted:
        require(p.sequence<len(clock) and clock[p.sequence]==p,'unbound')
        if groups:
            require(p.sequence>groups[-1][-1].sequence,'order')
        if not groups or p.sequence!=groups[-1][-1].sequence+1:
            groups.append([])
        groups[-1].append(p)
    calls=[]
    for group in groups:
        bounds=[group[0].pts,group[-1].pts]
        received=fetch(bounds)
        require(received==group,'expanded_or_changed')
        calls.append(dict(closed=bounds,actual=[p.record() for p in received]))
    return calls
