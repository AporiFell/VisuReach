"""Recompute URO-05 headline claims from committed results; no media needed."""
from pathlib import Path
import json
from statistics import median

d=Path(__file__).resolve().parents[1]/"results"
def read(name):return json.loads((d/name).read_bytes())
def n(x):return round(x,3)
def m(x):return n(x/2**20)
def cpu(x):return sum(v for k,v in x.items() if k.endswith(("user","sys","system")))
def exact(a,b):
    return all(a.get(k)==b.get(k) for k in ("checks","verification","attestation","normalized","semantic_status"))
def natives(r):
    return {k:v for k,v in r["native_files"].items() if k.rsplit("/",1)[-1] in
            ("routes.json","measurements.json.gz","relations-receipt.json")}
def complete(d):
    s=d["supervisor"]
    r=d["request"]
    return {"wall":n(s["wall"]),"cpu_worker_subtree":n(s["children_user"]+s["children_sys"]),
            "cpu_monitor":n(s["self_user"]+s["self_sys"]),
            "rss_mib":m(d["peaks"]["rss"]["rss"]),
            "pss_mib":m(d["peaks"]["pss"]["pss"]),
            "uss_mib":m(d["peaks"]["uss"]["uss"]),
            "proof":r["verification"]["pts"],
            "roots":r["measurement"]["relation_roots"],
            "spatial":r["details"]["spatial"],
            "evolution":r["measurement"]["evolution_records"],
            "analysis_decoded":sum(j["decoded"] for j in r["legs"]),
            "analysis_emitted":sum(j["emitted"] for j in r["legs"]),
            "original_and_proof_decoded":[j["decoded"] for j in r["mcp"]["decoded"]],
            "original_and_proof_emitted":[j["encoded"] for j in r["mcp"]["decoded"]]}
def partial(d):
    s=d["supervisor"]
    p=d["pages"] or {}
    return {"status":d["status"],"wall":n(s["wall"]),"cpu_worker_subtree":n(s["children_user"]+s["children_sys"]),
            "cpu_monitor":n(s["self_user"]+s["self_sys"]),
            "rss_mib":m(d["peaks"]["rss"]["rss"]),
            "pss_mib":m(d["peaks"]["pss"]["pss"]),
            "last_started":d["stage"],"last_completed":d["completed_stages"][-1]["label"] if d["completed_stages"] else None,
            "pairs_durable":p.get("pairs_done"),"pairs_total":p.get("pairs_planned"),"proof_emitted":bool(d.get("verified_before_audit"))}

def summary():
    stock=read("298-stock.json")
    b=read("298-profile.json")
    c=read("298-joint.json")
    generated=[read(f"smoke-abba-{i}.json") for i in range(1,5)]
    assert len(generated)==4 and [x["variant"] for x in generated]==["profile","joint","joint","profile"]
    assert all(x["status"]=="complete" and exact(x["request"],generated[0]["request"]) for x in generated)
    assert all(natives(x["request"])==natives(generated[0]["request"]) for x in generated)
    info=dict(stock=dict(wall=n(stock["launch_wall"]),cpu_with_monitor=n(stock["cpu_with_monitor"]),
                         rss_mib=m(stock["tree_peak_rss"]),status=stock["status"]),
              natural_298=[complete(x) if x["status"]=="complete" else partial(x) for x in (b,c)],
              smoke_abba=[complete(x) for x in generated],
              pairs_curve=[{k:x[k] for k in ("frames","edges","roots","cross_native_windows","windows_with_roots","unique_with_duplicate_modes")} for x in read("plan-curve.json")],
              natural_381=[complete(x) if x["status"]=="complete" else partial(x) for x in (read("381-joint.json"),read("381-profile.json"))])
    if all(x["status"]=="complete" for x in (stock,b,c)):
        info["natural_298_exact"] = exact(stock,b["request"]) and exact(stock,c["request"])
        info["natural_298_native_bytes_exact"] = natives(stock)==natives(b["request"])==natives(c["request"])
        info["native_298"]=natives(stock)
    audits=read("298-audit-abba.json")["runs"]
    def dig(x):
        return [(f["raw"],f["content_digest"]) for f in x["files"]]
    assert len(audits)==8 and all(dig(x)==dig(audits[0]) for x in audits)
    info["audit_abba"]={k:{label:n(median(val(x) for x in audits if x["arm"]==k)) for label,val in
                           [("wall",lambda x:x["delta"]["wall"]),("cpu",lambda x:cpu(x["delta"])),("rss_mib",lambda x:x["maxrss_kib"]/1024),
                            ("rchar_mib",lambda x:x["delta"]["rchar"]/2**20),("read_mib",lambda x:x["delta"]["read_bytes"]/2**20)]}
                       for k in "AB"}
    return info

if __name__=="__main__":print(json.dumps(summary(),indent=2,ensure_ascii=False))
