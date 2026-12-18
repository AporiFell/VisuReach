"""Proof-bounded E root closure on the original clock, not a time crop."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from fractions import Fraction
from math import isfinite


def require(ok, why):
    if not ok:
        raise ValueError(why)


class Plan:
    def __init__(self, clock, modes, time_base):
        tb = Fraction(time_base)
        self.pts = tuple(x["pts"] for x in clock)
        require(tb > 0 and self.pts and all(type(p) is int for p in self.pts)
                and all(a < b for a,b in zip(self.pts,self.pts[1:])), "invalid original clock")
        seconds = [x["seconds"] for x in clock]
        require(all(type(t) in (int,float) and isfinite(t) for t in seconds)
                and all(a < b for a,b in zip(seconds,seconds[1:])), "invalid native clock")
        self.modes = {pair: tuple(names) for pair,names in modes.items()}
        out = defaultdict(list)
        self.fallback = None
        # Never change the native floating-point recipe. Fail conservatively if
        # its window membership disagrees with exact source PTS for this pin.
        if any(int(t//30) != (p * tb) // 30 for p,t in zip(self.pts,seconds)):
            self.fallback = "clock window disagreement"
        for edge,names in sorted(self.modes.items()):
            require(len(edge)==2 and all(type(i) is int and 0<=i<len(clock) for i in edge),
                    "bad native edge endpoint")
            i,j = edge
            if set(names)&{"near","long"}:
                if i>=j or int(seconds[i]//30)!=int(seconds[j]//30):
                    self.fallback = "unproven planner boundary"
                out[i].append(edge)

        def prefixes():
            for i,edges in out.items():
                for left in edges:
                    for right in out.get(left[1], ()):
                        thirds = tuple(out.get(right[1], ()))
                        furthest = thirds[-1][1] if thirds else right[1]
                        yield self.pts[i], self.pts[furthest], left, right, thirds

        self.start = sorted(prefixes()) if self.fallback is None else []
        self.end = sorted(self.start, key=lambda v:v[1])
        self.starts = [v[0] for v in self.start]
        self.ends = [v[1] for v in self.end]

    def roots(self, q):
        lo, hi = q.start_pts, q.end_pts
        if q.channel != "E":
            return ({(i,j) for (i,j), names in self.modes.items()
                     if self.pts[i]<=hi and self.pts[j]>=lo and (q.channel!="R0" or "near" in names)},
                    set(), None)
        if self.fallback:
            return set(),set(),self.fallback
        n, m = bisect_right(self.starts, hi), bisect_left(self.ends, lo)
        subset = self.start[:n] if n<=len(self.end)-m else self.end[m:]
        roots, competition = set(),set()
        for start,end,left,right,thirds in subset:
            if start>hi or end<lo:
                continue
            roots.update((left,right))
            # Dropping an earlier successful third can create a false visible
            # extension even if that earlier result does not intersect.
            if thirds and self.pts[thirds[-1][1]]>=lo:
                roots.update(thirds)
                competition.update(thirds)
        return roots,competition,None
