"""DDEE-01: research-only synchronous tool bridge and exact native projection."""
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import file_digest, sha256
import json
from pathlib import Path
import secrets
from time import perf_counter_ns
from types import FunctionType

import closure
from closure import Grant, Query, Target, digest, project, wire
from planner import Plan, require

CHANNELS = ("R0","R1","R3","R4","E")
PIN = "d87a482b9eb5034f5500dfa51cf90e4da48fa642776a18925cbdcc7fec7517b2"
ROLES = {
    "nav": ("VisuReach-compatible exact source addresses (candidate only)", "available"),
    "relations": ("EvidenWeft full-plane ordered relation projections", "available"),
    "dacf": ("Full support change advisory; not replaced by relation subranges", "not_bound"),
    "amr": ("Refine a proposed PTS range; native ROI is not an object claim", "not_bound"),
    "aks_l": ("Independent query-conditioned locator, not a relationship verifier", "not_bound"),
    "prediloom": ("Structured task planner; no live routing experiment", "not_bound"),
}

@dataclass(frozen=True)
class Criterion:
    bounds: tuple
    channel: str
    exact_pts: int | None = None
    object_hint: str | None = None
    roi: tuple | None = None
    dimension: str = "full-image-plane"
    history: bool = False
    competitors: tuple = ()
    evidence: str = "measurement_only"
    budget: int = 16

    def validate(self, pts):
        lo,hi=self.bounds
        require(type(lo) is type(hi) is int and pts[0]<=lo<=hi<=pts[-1], "invalid closed range")
        require(self.channel in CHANNELS and type(self.history) is bool
                and self.evidence in ("measurement_only","independent_required")
                and type(self.budget) is int and 1<=self.budget<=2048,
                "invalid relation request")
        # Exact PTS means exactly a given source tick; never nearest-neighbor.
        if self.exact_pts is not None:
            require(type(self.exact_pts) is int and lo==hi==self.exact_pts,
                    "exact PTS must equal both closed bounds")
        if self.roi is not None:
            require(len(self.roi)==4 and all(type(x) is int for x in self.roi)
                    and min(self.roi[:2])>=0 and min(self.roi[2:])>0, "invalid native ROI")
        require(self.object_hint is None or type(self.object_hint) is str, "invalid object hint")
        require(type(self.dimension) is str and type(self.competitors) in (list,tuple)
                and all(type(x) is str for x in self.competitors), "invalid dimension/competitor")


    def supported(self):
        return (self.roi is None and self.object_hint is None and self.dimension=="full-image-plane"
                and (not self.history or self.channel=="E"))


class Demand:
    """Host-private session. Nothing here authenticates a caller or creates permissions."""
    def __init__(self,path,meta,clock,grant,authorize,full,*,limit=128<<20,threshold=None):
        self.path=Path(path).resolve(strict=True)
        self.meta,self.clock=json.loads(wire([meta,clock]))
        self.grant,self.authorize,self.full=grant,authorize,full
        self.closed=False
        self.task=None
        self.threshold=threshold
        self.guard()
        require(threshold is None or Fraction(0)<threshold<=Fraction(1), "invalid sweep policy")
        require(sha256(Path(closure.__file__).read_bytes()).hexdigest()==PIN, "unknown demand kernel")
        self._full=None
        self.task=closure.Task(self.path,self.meta,self.clock,grant,self._fallback,limit=limit)
        self.plan=Plan(self.clock,self.task.modes,meta["time_base"])
        old=closure.Task.evaluate
        # The only replacement is graph selection. No changes to the pinned
        # decoder, root numeric kernel, witness tracker, join, or projection.
        self._native=FunctionType(old.__code__, old.__globals__|{"graph":self.graph},
                                  argdefs=old.__defaults__, closure=old.__closure__)
        self._native.__kwdefaults__=old.__kwdefaults__
        self.candidates={}
        self.verified=[]
        self.round=0
        self.guard()

    def graph(self, clock, modes, q):
        require(clock is self.task.clock and modes is self.task.modes, "unexpected native input")
        return self.plan.roots(q)

    def close(self):
        self.closed=True
        if self.task is not None:
            self.task.cancel()
        self._full=None
        if hasattr(self,"candidates"):
            self.candidates.clear()
            self.verified.clear()

    def guard(self, *, hash_source=True):
        try:
            require(not self.closed and self.grant.authorized and self.authorize(self.grant) is True,
                    "stale or unauthorized grant")
            if hash_source:
                with self.path.open("rb") as media:
                    require(file_digest(media,"sha256").hexdigest()==self.grant.source,
                            "source revision changed")
        except Exception:
            self.close()
            raise

    def _fallback(self):
        if self._full is None:
            # Whole-source grant has already been checked. Keep one private
            # oracle for a known unsupported-plan fallback, never on mismatch.
            doc=wire(self.full())
            if len(doc)>self.task.limit-self.task.bytes:
                raise MemoryError("fallback retained-document budget")
            self._full=doc
        return json.loads(self._full)

    def query(self,c):
        self.guard(hash_source=False)  # native Task verifies the bytes itself on dispatch
        c.validate(self.plan.pts)
        if not c.supported():
            return dict(kind="Measurement",status="UNKNOWN",query=asdict(c),
                        reason="ROI/identity/dimension/history unsupported by this pin",
                        rows=None,dependency_support=[],computed_bounds=None,
                        outside="NOT_COMPUTED",evidence="NOT_OBSERVED")
        q=Query(self.grant.source,0,self.meta["time_base"],*c.bounds,c.channel)
        roots,_,reason=self.plan.roots(q)
        want=q
        sweep=False
        if self.threshold is not None and not reason:
            wide=Query(q.source_sha256,q.stream,q.time_base,self.plan.pts[0],self.plan.pts[-1],q.channel)
            base,_,_=self.plan.roots(wide)
            missing=lambda es: {e for e in es if (self.task.base,q.channel,"full-image-plane",
                                                   ("ordered-measurements",),e) not in self.task.state}
            need,remaining=missing(roots),missing(base)
            if need and remaining and Fraction(len(need),len(remaining))>=self.threshold:
                q,sweep=wide,True
        try:
            rows,stats=self._native(self.task,Target(q),self.grant)
            if sweep:
                if q.channel=="E":
                    rows=[row for row in rows if row[2]["pts"][0]<=want.end_pts
                          and row[2]["pts"][-1]>=want.start_pts]
                else:
                    rows=[row for row in rows if row[1][0]<=want.end_pts and row[1][-1]>=want.start_pts]
            self.guard()
        except (OSError, InterruptedError, MemoryError):
            self.close()
            raise
        status=stats["status"]
        if status!="FULL_FALLBACK":
            count=sum(len(x[-1]["measurements"] if c.channel=="R0" else x[-1])
                      for x in rows) if c.channel!="E" else len(rows)
            status="MEASURED" if count else "NOT_FOUND"
        return dict(kind="Measurement",status=status,query=asdict(c),
                    rows=rows,dependency_support=[dict(ordinal=i,pts=self.plan.pts[i])
                          for i in stats.get("support",list(range(len(self.clock))))],
                    actual_new_roots=stats.get("new"), remaining_state_is_not_evidence=True,
                    computed_bounds=list((q.start_pts,q.end_pts)) if not reason else [self.plan.pts[0],self.plan.pts[-1]],
                    in_request_source_pts=sum(want.start_pts<=p<=want.end_pts for p in self.plan.pts),
                    independently_observed=list(self.verified),outside="NOT_COMPUTED",
                    evidence="NOT_OBSERVED",sweep=sweep,stats=stats)

    def navigation(self,bounds,limit):
        self.guard()
        require(type(limit) is int and 1<=limit<=64, "bad candidate budget")
        lo,hi=bounds
        require(type(lo) is type(hi) is int and self.plan.pts[0]<=lo<=hi<=self.plan.pts[-1],
                "bad navigation span")
        import bisect
        a,b=bisect.bisect_left(self.plan.pts,lo),bisect.bisect_right(self.plan.pts,hi)
        n,k=b-a,min(b-a,limit)
        ids=[a+i*(n-1)//max(1,k-1) for i in range(k)]
        self.round+=1
        cid="nav"+str(self.round)
        rows=[]
        for i in ids:
            row=dict(call_id=cid,id=str(i),ordinal=i,pts=self.plan.pts[i],
                     source=self.grant.source,stream=0,time_base=self.meta["time_base"])
            self.candidates[cid,str(i)]=row
            rows.append(row)
        self.guard()
        return dict(kind="Candidate",status="CANDIDATE" if rows else "NOT_FOUND",
                    rows=rows,evidence="NOT_OBSERVED",
                    limits="exact in-range source addresses only, no semantic relevance claim")

    def take_evidence(self,refs,verifier,*,limit):
        require(refs and len(set(refs))==len(refs) and len(refs)<=limit, "bad evidence references")
        self.guard()
        addressed=[self.candidates[r] for r in refs]
        value=verifier(json.loads(wire(addressed)))
        require(type(value) is dict and len(value["observations"])==len(addressed), "incomplete proof")
        originals=value["observations"]
        for row,original in zip(addressed,originals,strict=True):
            for k in ("source","stream","time_base","pts","ordinal"):
                require(row[k]==original[k] and type(row[k]) is type(original[k]), "foreign proof binding")
            require(type(original["independent_sha256"]) is str
                    and len(original["independent_sha256"])==64
                    and all(c in "0123456789abcdef" for c in original["independent_sha256"]),
                    "bad receipt")
        self.guard()
        self.verified.extend(json.loads(wire(originals)))
        return dict(kind="Evidence",status="OBSERVED",**value)

    def dispatch(self, packet):
        require(type(packet) is dict and {"op"}<=packet.keys(), "invalid action")
        op=packet["op"]
        if op=="info":
            self.guard()
            return dict(kind="Source",source=self.grant.source,stream=0,
                        time_base=self.meta["time_base"],n=len(self.clock),
                        bounds=[self.plan.pts[0],self.plan.pts[-1]],capabilities=ROLES)
        if op=="nav":
            return self.navigation(packet["bounds"],packet.get("limit",4))
        if op=="relations":
            return self.query(Criterion(**packet["query"]))
        if op=="expand":
            new,old=Criterion(**packet["query"]),Criterion(**packet["previous"])
            require(new.channel==old.channel and new.bounds[0]<=old.bounds[0]
                    and new.bounds[-1]>=old.bounds[-1], "not an expansion")
            return self.query(new)
        if op=="stop":
            self.close()
            return dict(kind="Stop",status="UNKNOWN",reason="no bound semantic answerer")
        if op in ROLES and ROLES[op][1]=="not_bound":
            self.guard()
            return dict(kind="Measurement",status="NOT_COMPUTED",evidence="NOT_OBSERVED",
                        reason="not available in this research host")
        raise ValueError("unsupported action")
