"""Host-side DDEE tools; optional native observations are separately bound."""
from fractions import Fraction
from hashlib import file_digest
import argparse
import gzip
import json
from pathlib import Path
from secrets import token_hex
import sys
import tempfile

from closure import Grant, Query, bind, digest, wire
from executor import Criterion, Demand
from planner import require


class ToolSession:
    """Single synchronized conversation. The host owns authorization and verification."""
    def __init__(self,task,*,limit_steps=32,limit_observations=4,verify=None):
        require(type(limit_steps) is int and 1<=limit_steps<=256
                and type(limit_observations) is int and 0<=limit_observations<=64,
                "invalid session budget")
        self.task,self.left,self.observations,self.verify=task,limit_steps,limit_observations,verify
        self.scan=None

    def step(self, action):
        require(type(action) is dict and "op" in action and self.left>0, "invalid or exhausted request")
        self.task.guard(hash_source=False)
        self.left-=1
        op=action["op"]
        t=self.task
        if op=="relations" or op=="expand":
            c=Criterion(**action["query"])
            c.validate(t.plan.pts)
            if not c.supported():
                return t.dispatch(action)
            q=Query(t.grant.source,0,t.meta["time_base"],*c.bounds,c.channel)
            roots,_,reason=t.plan.roots(q)
            # For one request, charge every new channel-root, including E's
            # mandatory witnesses outside the requested range. No partial answer.
            # Optional sweep is disabled in this narrow interactive route.
            require(t.threshold is None,"budgeted tool does not permit opportunistic sweep")
            missing=sum((t.task.base,q.channel,"full-image-plane",("ordered-measurements",),e)
                        not in t.task.state for e in roots)
            # Full fallback executes all native channels, so a bound for the
            # requested channel alone does not grant fallback budget.
            if reason:
                return dict(kind="Measurement",status="UNKNOWN",reason=reason,
                            native_full_fallback_requires_host=True,outside="NOT_COMPUTED",
                            evidence="NOT_OBSERVED")
            if missing>c.budget:
                return dict(kind="Measurement",status="NOT_COMPUTED",reason="root budget",
                            required_new_roots=missing,outside="NOT_COMPUTED",evidence="NOT_OBSERVED")
            return t.dispatch(action)
        if op=="verify":
            if self.verify is None:
                return dict(kind="Evidence",status="NOT_OBSERVED",reason="no verified delivery binding")
            refs=tuple((r["call_id"],r["id"]) for r in action["refs"])
            remaining=self.observations
            require(0<len(refs)<=remaining,"observation budget")
            self.observations-=len(refs)  # charge failed attempts as well
            return t.take_evidence(refs,self.verify,limit=remaining)
        if op=="amr":
            t.guard()
            lo,hi=action["bounds"]
            require(type(lo) is type(hi) is int and t.plan.pts[0]<=lo<=hi<=t.plan.pts[-1],
                    "wrong closed scope")
            roi=action.get("roi")
            if roi is not None:
                require(type(roi) is list and len(roi)==4 and all(type(x) is int for x in roi),"wrong ROI")
            from evidenweft_runtime.dacf_amr import refine_amr_scope
            result=refine_amr_scope(str(t.path),(lo,hi),roi=roi,level="nested" if roi else "time",
                                    source_binding=(t.meta,t.clock))
            t.guard()
            return dict(kind="Candidate",status="CANDIDATE" if result["candidate_pts"] else "NOT_FOUND",
                        operation="AMR scope refinement (not object-level measurement)",result=result,
                        evidence="NOT_OBSERVED")
        if op=="dacf":
            k=action.get("limit",4)
            require(type(k) is int and 1<=k<=64,"bad advisory budget")
            t.guard()
            from evidenweft_runtime.indexing import low_level_scan
            reused=self.scan is not None
            if self.scan is None:
                scan=low_level_scan(t.path,t.meta,t.clock)
                require(scan["raster_count"]==len(t.clock) and scan["frames"]==t.clock
                        and all(row["pts"]==list(t.plan.pts[i:i+2]) for i,row in enumerate(scan["edges"]))
                        and len(scan["edges"])==len(t.clock)-1,"incomplete DACF support")
                raw=wire({k:scan[k] for k in ("edges","raster_count","analysis_size")})
                if len(raw)>min(4<<20,t.task.limit):
                    raise MemoryError("DACF pilot state cap")
                self.scan=raw
            t.guard()
            scan=json.loads(self.scan)
            x=sorted(scan["edges"],key=lambda x:(-x["raw_mad"],x["pts"]))
            return dict(kind="Measurement",status="MEASURED",operation="native DACF input: full support change cues",
                        advisory_only=True,scope="all source timestamps",edges=len(x),
                        decoded_rasters=0 if reused else scan["raster_count"],reused=reused,
                        largest_measured_changes=x[:k],evidence="NOT_OBSERVED")
        if op=="info":
            x=t.dispatch(action)
            x["capabilities"]=dict(x["capabilities"],
                amr=["verified argument binding and candidate scope only","available"],
                dacf=["full-support measured change cues; no semantics","available"],
                verify=["independent native source inspection; no verdict inference",
                        "available" if self.verify else "not_bound"])
            x["budget"]=dict(steps=self.left,observations=self.observations)
            return x
        return t.dispatch(action)

    def close(self):
        self.scan=None
        self.task.close()

def serve(source,sha,reader,writer):
    """Explicit one-video authorization passed only by host, not provider actions."""
    bind()
    from measurements import tree
    from evidenweft_runtime import index_full_source,relations as r
    path=Path(source).resolve(strict=True)
    with path.open("rb") as media:
        require(file_digest(media,"sha256").hexdigest()==sha,"wrong adopted source")
    meta,clock=r.probe_source(path)
    require(meta["sha256"]==sha,"revised source")
    grant=Grant(token_hex(16),sha,1)
    with tempfile.TemporaryDirectory(prefix="ddee-protocol-") as tmp:
        def full():
            rt=tree()
            if not (Path(tmp)/"manifest.json").exists():
                index_full_source(path,tmp,runtime_root=rt)
            r.compute_relations(path,tmp,runtime_root=rt)
            return json.loads(gzip.decompress((Path(tmp)/"measurements.json.gz").read_bytes()))
        # The fixture verifier tests exact original RGB predicates; never
        # attach it to another video or to an arbitrary claim.
        verify=None
        if sha=="2396db6d48ebaa888006f9cb4dd5e1bc5b93da082e47493bd1131fca71c76571":
            def verify(rows):
                from importlib.util import spec_from_file_location,module_from_spec
                spec=spec_from_file_location("ddee_native_proof",Path(__file__).resolve().parent.parent/
                                             "demand-relationships/evidence.py")
                original=module_from_spec(spec)
                spec.loader.exec_module(original)
                ids=[x["ordinal"] for x in rows]
                require(ids in ([0],[0,8]),"no fixture claim for these addresses")
                proof=original.proof(path,sha,ids)
                return dict(observations=[{k:row[k] for k in ("source","stream","time_base","pts","ordinal")}|
                                          {"independent_sha256":seal}
                                          for row,seal in zip(rows,proof["seals"],strict=True)],
                            fixed_claims=proof["verdicts"])
        session=ToolSession(Demand(path,meta,clock,grant,lambda g:g==grant,full),verify=verify)
        try:
            while not session.task.closed:
                line=reader.readline(65537)
                if not line:
                    break
                require(len(line)<=65536 and line.endswith("\n"),"input cap exceeded")
                action=json.loads(line)
                writer.write(wire(session.step(action)).decode()+"\n")
                writer.flush()
        finally:
            session.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True)
    p.add_argument("--authorized-sha256",required=True)
    a=p.parse_args()
    serve(a.source,a.authorized_sha256,sys.stdin,sys.stdout)
