"""Clarify switch behavior where 80% heuristics actually extend scope; not timed."""
from fractions import Fraction
import gzip
import json
from pathlib import Path
import sys
import tempfile

from closure import Grant, Query, bind, project, wire
from executor import Criterion, Demand

def check(path):
    bind()
    from evidenweft_runtime import index_full_source, relations as r
    from measurements import tree
    src,clock=r.probe_source(path)
    assert len(clock)==51 and src["sha256"]=="2396db6d48ebaa888006f9cb4dd5e1bc5b93da082e47493bd1131fca71c76571"
    grant=Grant("fixed-switch",src["sha256"],1)
    with tempfile.TemporaryDirectory() as tmp:
        rt=tree()
        index_full_source(path,tmp,runtime_root=rt)
        r.compute_relations(path,tmp,runtime_root=rt)
        doc=json.loads(gzip.decompress((Path(tmp)/"measurements.json.gz").read_bytes()))
        t=Demand(path,src,clock,grant,lambda g:g==grant,lambda:doc,threshold=Fraction(4,5))
        try:
            p=clock[0]["pts"]
            last=clock[-1]["pts"]
            oracle=lambda lo,hi: project(doc,Query(src["sha256"],0,src["time_base"],lo,hi,"E"))
            small=t.query(Criterion((1501,1502),"E",history=True))
            assert wire(small["rows"])==wire(oracle(1501,1502)) and not small["sweep"]
            old=len(small["actual_new_roots"])
            all_roots=93
            for row in clock:
                q=Query(src["sha256"],0,src["time_base"],p,row["pts"],"E")
                roots,_,_=t.plan.roots(q)
                needed=len(roots)-old
                if Fraction(4,5)<=Fraction(needed,all_roots-old)<1:
                    break
            else:
                raise ValueError("no actual scope expansion control")
            changed=t.query(Criterion((p,q.end_pts),"E"))
            assert changed["sweep"] and changed["computed_bounds"]==[p,last] and q.end_pts<last
            assert changed["stats"]["reused"]==old and len(changed["actual_new_roots"])==all_roots-old
            assert wire(changed["rows"])==wire(oracle(p,q.end_pts))
            repeated=t.query(Criterion((p,last),"E"))
            assert not repeated["sweep"] and not repeated["actual_new_roots"]
            assert repeated["stats"]["reused"]==all_roots and wire(repeated["rows"])==wire(oracle(p,last))
            print(json.dumps(dict(status="PASS",requested_upper=q.end_pts,actual_upper=last,
                                 reused=old,new=all_roots-old,requested_new=needed,
                                 subsequent_new=0,subsequent_reused=all_roots)))
        finally:
            t.close()

if __name__=="__main__":
    check(Path(sys.argv[1]).resolve())
