"""Read-only audit of saved URO-03 live controls; never substitutes for execution."""
import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE/(name+".json")).read_text())


def digest(v):
    return sha256(json.dumps(v,allow_nan=False,ensure_ascii=False,sort_keys=True,
                             separators=(",",":")).encode()).hexdigest()


def audit():
    assert __debug__
    bench = load("results")
    assert bench["baseline"]=="960f806af62e8410dd8e60a48c29f384caa1001d"
    assert len(bench["rows"])==12
    refs={}
    joint=load("joint")
    assert [r["policy"] for r in joint]==["strict","fast_exact","fast_exact","strict"]
    for r in bench["rows"] + joint:
        group = ("joint" if "policy" in r else r["case"])
        check=r["checks"]
        proof=check["verified"]
        assert refs.setdefault(group,digest(check))==digest(check)
        assert check["source"]==proof["source"] and proof["semantic_support"]=="requires_independent_review"
        assert (proof["stream"],proof["ordinal"],proof["pts"],proof["time_base"])==(0,0,0,"1/1000")
        assert check["status"]=="UNKNOWN" and r["mcp"]["originals"]==1
        assert all(r["cost"][k]>0 for k in ("wall_ns","cpu_ns","tree_rss_peak_bytes"))
        assert r["roi_supported"]=={"wide":43,"once":17}.get(group,68)
        assert r["dimension_windows"]=={"wide":15,"once":3}.get(group,12)
        if group!="once":
            assert r["full_index"]==r["extensions"]["dacf_frames"]==r["extensions"]["relation_frames"]==17
            assert r["evolution"]==(0 if group=="wide" else 28)
        if r["cap"] is not None:
            c=r["store"]
            assert c["peak_retained"]<=r["cap"] and c.get("releases",0)==c.get("hits",0)==len(r["edges"])
            assert r["physical"]["roi_hits"]+r["roi_emitted"]==r["roi_supported"]
            assert r["analysis_plane_outputs"]==r["full_index"]+r["physical"].get("global_emitted",0)+r["roi_emitted"]
        if group=="joint":
            stock = r["policy"]=="strict"
            assert r["semantic"]["image_encodings"]==(18 if stock else 9)
            assert r["semantic"]["text_encodings"]==(4 if stock else 2)
            assert r["semantic"]["field_pairs"]==36 and r["vector_released"] and r["model_dropped"]
            assert r["lifecycle"]["loads"]==1 and r["analysis_plane_outputs"]==(119 if stock else 51)
    pair=load("all_layers")
    assert len(pair)==2 and pair[0]["checks"]==pair[1]["checks"]
    for i,r in enumerate(pair):
        assert r["clock_released"] and r["vector_released"] and r["model_dropped"]
        assert r["clock"]["raw_sha"]==pair[0]["clock"]["raw_sha"]
        assert r["native"]["index_starts"]==1-i and len(r["native"]["decoded"])==2
        assert r["clock_store"].get("hits",0)==i
        assert r["analysis_plane_outputs"]==[119,51][i] and r["evolution"]==28
        assert r["semantic"]["image_encodings"]==[18,9][i] and r["semantic"]["text_encodings"]==[4,2][i]
        assert r["semantic"]["field_pairs"]==36 and r["dimension_windows"]==12
        assert r["checks"]["status"]=="UNKNOWN" and r["native"]["originals"]==1
        stamp,=r["attest"]
        assert all(stamp[k]==pair[0]["attest"][0][k] for k in
                   ("attachment_sha256","png_sha256","pts","source_frame","time_base","rgb"))
        assert stamp["rgb"]==r["checks"]["verified"]["sha256_rgb"]
        assert stamp["in_catalog"] is (None if i else True)
    decoders=load("decoder_audit")
    assert len(decoders)==4
    for x in decoders:
        assert x["check_sha256"]==refs[x["case"]]
        for metric in ("decoded","emitted"):
            assert sum(l[metric] for l in x["legs"])==x["total_"+metric]
        assert x["total_emitted"]<=x["total_decoded"]
    png=load("png_order")
    assert len(set(x["png_sha"] for x in png))==1
    assert [x["rgb_exact"] for x in png]==[True,False,True,False,True]
    print("Verified 12 EW, 4 decoder diagnostics, 4 joint, 2 all-layer and 5 PNG controls.")


if __name__=="__main__":
    audit()
