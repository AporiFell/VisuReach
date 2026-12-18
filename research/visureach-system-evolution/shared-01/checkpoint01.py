"""Offline verification. Does not open video, execute a locator or publish evidence."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from readout01 import HERE, main, lines, require, PINS, NAMES
from tables01 import render

BASE = ["24a6975c97181ae02b1698920dafe00303cb995d","0775af6a84cf6d64bfac84198ccd11a461c817d8",
        "4a69e54c5678d7d6d53f92ca9e380f5645276cd7","6e9485dae267c17a117e5d5c06e7517c95b62425"]
OUT = HERE/"results"


def not_different(counts):
    return not any(key.startswith("different_") and value for key,value in counts.items())


def verify():
    for pin in BASE:
        subprocess.run(["git","merge-base","--is-ancestor",pin,"HEAD"],cwd=HERE,check=True)
    subprocess.run(["git","diff","--exit-code",BASE[1],"--","../../../video_observer_offline060",
                    "../uro-10","../uro-06","../aks-l-qcsf6"],cwd=HERE,check=True)
    subprocess.run(["git","diff","--exit-code",BASE[2],"--","../ddee-01","../ddee-02",
                    "../demand-relationships"],cwd=HERE,check=True)
    subprocess.run(["git","diff","--exit-code",BASE[3],"--","../ner-02"],cwd=HERE,check=True)
    main(OUT,False)
    summary=json.loads((OUT/"summary.json").read_text())
    require(render(summary)==(OUT/"TABLES.md").read_text(),"table drift")
    standalone,=lines(OUT/"full298.jsonl")
    require(standalone["status"]=="complete" and standalone["full_verified"]
            and standalone["matches_frozen"] and standalone["full_counts"]["relation_roots"]==3818,
            "full request not exact")
    ref=json.loads((HERE.parent/"ner-02/results/298-all-audit-trace.json").read_bytes())["result"]
    matrix=lines(OUT/"native.jsonl")
    require([x["arm"] for x in matrix]==["stock","audit","pair","pyramid","pyramid","pair"]
            and all(x["counts"]["roots"]==96 for x in matrix),"incomplete diagnostic")
    whole=lines(OUT/"subgraph.jsonl")
    require([r["arm"] for r in whole]==["combined","pyramid"] and all(x["counts"]["roots"]==3818 for x in whole),"incomplete graph")
    shadow,=lines(OUT/"shadow.json")
    require(shadow["frozen_fallback"] and shadow["checked"]==12,"incomplete shadow audit")
    source = PINS[NAMES["298"]]
    require(shadow["source"]==source and shadow["shadow"]["points"]>0 and
            shadow["compatible"]==not_different(shadow["shadow"]), "unbound audit")
    require(whole[0]["metrics"]["pairs_possible"]==
            whole[0]["metrics"]["elided_norms"]+whole[0]["metrics"]["exact_norms"],
            "incomplete SIFT counts")
    for row in [*matrix,*whole]:
        require(row["info"]["source"]==source and row["info"]["frames"]==1156
                and row["wall"]>0 and row["cpu"]>0,"invalid diagnostic input")
        if row["arm"] in ("pyramid","combined","audit"):
            m=row["metrics"]
            require(m["hits"]+m["builds"]==2*(m["pairs_13"]+m["pairs_15"]),
                    "bad pyramid accounting")
    files={}
    for file in sorted(HERE.rglob("*")):
        if not file.is_file() or file.name=="CHECKPOINT.json" or "__pycache__" in file.parts:
            continue
        if file.is_relative_to(OUT):
            require(file.suffix in (".jsonl",".json",".md",".svg"),"unexpected media")
            require(not any(tag in file.read_bytes() for tag in
                    (b"/workspace/",b"/tmp/",b"data:image/",b"X-Amz-",b"Bearer ",b"file://",
                     b"attachment_sha256",b"video_path",b".mp4")),"private data")
        files[str(file.relative_to(HERE))] = sha256(file.read_bytes()).hexdigest()
    return dict(status="RESEARCH_ONLY",qcsf6="PARTIAL",baselines=BASE,
                ew="323df669bb806984e18c25b3a75756504d646491",
                session="one whole-source grant; no persisted execution or evidence cache",
                primary={"298":"A + B/C/D/E 12 rounds","381":"B/C/D/E 10 rounds + D/E 2 follow-ups",
                         "644":"B/C/D/E 10 rounds + D/E 2 follow-ups"},
                native=dict(production_enabled=False,
                            cross_abi_96_exact=not_different(matrix[1]["metrics"]),
                            signature_96_equal=len({x["seal"] for x in matrix})==1,
                            cross_abi_shadow_exact=shadow["compatible"],
                            complete_ner_seal={r["arm"]:r["seal"]==ref["seal"] and
                                r["counts"]==ref["counts"] for r in whole}),
                independent_pixel_proof=True,semantic_agent_acceptance=None,
                long_whole_request=None,paid_api_calls=0,sha256=files)


if __name__=="__main__":
    result=verify()
    dest=HERE/"CHECKPOINT.json"
    if "--write" in sys.argv:
        dest.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    else:
        require(json.loads(dest.read_bytes())==result,"checkpoint drift")
    print("Checkpoint verified",len(result["sha256"]),"files",result["native"])
