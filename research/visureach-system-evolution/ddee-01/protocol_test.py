"""Live tool protocol: fixture bound source, separate native verification, no live QA."""
from io import StringIO
from pathlib import Path
import json
import sys
from tool_api import serve


ACTIONS=[
    {"op":"info"},
    {"op":"nav","bounds":[0,1600],"limit":2},
    {"op":"amr","bounds":[1400,1600],"roi":[80,65,26,26]},
    {"op":"relations","query":{"bounds":[1501,1502],"channel":"E","budget":1}},
    {"op":"relations","query":{"bounds":[1501,1502],"channel":"E","budget":64,"history":True}},
    {"op":"expand","previous":{"bounds":[1501,1502],"channel":"E"},
     "query":{"bounds":[800,2200],"channel":"E","budget":64,"history":True}},
    {"op":"relations","query":{"bounds":[800,2200],"channel":"R4","roi":[80,65,26,26],
                               "object_hint":"same object"}},
    {"op":"dacf","limit":3},
    {"op":"dacf","limit":3},
    {"op":"verify","refs":[{"call_id":"nav1","id":"0"},{"call_id":"nav1","id":"8"}]},
    {"op":"stop"},
]

def check(path):
    expected="2396db6d48ebaa888006f9cb4dd5e1bc5b93da082e47493bd1131fca71c76571"
    target=StringIO()
    serve(path,expected,StringIO("".join(json.dumps(x)+"\n" for x in ACTIONS)),target)
    a,b,c,d,e,f,g,h,i,j,k=map(json.loads,target.getvalue().splitlines())
    assert a["n"]==51 and a["capabilities"]["verify"][1]=="available"
    assert b["kind"]=="Candidate" and [p["pts"] for p in b["rows"]]==[0,1600]
    assert c["result"]["candidate_pts"]==[1400,1600] and c["result"]["automatic_attachments"]==0
    assert d["status"]=="NOT_COMPUTED" and d["required_new_roots"]==19
    assert e["in_request_source_pts"]==0 and len(e["rows"])==28 and e["stats"]["reused"]==0
    assert f["stats"]["reused"]==19 and len(f["actual_new_roots"])==12 and f["evidence"]=="NOT_OBSERVED"
    assert g["status"]=="UNKNOWN" and g["rows"] is None
    assert h["decoded_rasters"]==51 and h["edges"]==50 and h["kind"]=="Measurement"
    assert i["decoded_rasters"]==0 and i["reused"] and i["largest_measured_changes"]==h["largest_measured_changes"]
    assert j["kind"]=="Evidence" and j["fixed_claims"]==["SUPPORTED","CONTRADICTED","UNKNOWN"]
    assert k["status"]=="UNKNOWN"
    print(json.dumps(dict(status="PASS",actions=len(ACTIONS),reused_witness_roots=19,
                         logical_dacf_support=51,fixed_proof=j["fixed_claims"]),separators=(",",":")))

if __name__=="__main__":
    check(Path(sys.argv[1]))
