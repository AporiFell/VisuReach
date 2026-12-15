"""Opt-in combined P10 subtitle export + CDE grouped original delivery/verification.

Runs disposable rc.5 research copies, not Q4's older default MCP tree.
Only freshly generated Phase 9 synthetic inputs, no inference or ASR.
"""
from argparse import ArgumentParser
import contextlib
import json
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile

HERE=Path(__file__).resolve().parent
P9=HERE.parent/"phase-9"
P10=HERE.parent/"phase-10"
sys.path[:0]=[str(P10),str(P9)]
import adapt
import batch
import media
import observe
import p10_proto
# The earlier verifier asserts source/task/provenance and exact subtitle receipts.
_spec=importlib.util.spec_from_file_location("q5_phase10_checks",P10/"run.py")
_checks=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_checks)
verify=_checks.verify


def build(out, arm):
    plugin=p10_proto.build(out,arm)
    if arm=="B":
        shutil.copy(P9/"transfer.mjs",plugin)
        batch.patch(plugin,adapt.replace)
    return plugin


def study(out,ew,pl):
    if not __debug__:
        raise RuntimeError("assertions are required")
    media.create(out/"media-lab")
    observe.build=build
    lab=observe.Lab(out/"media-lab",out/"work",ew,pl)
    experiments=[("dense8","text",8,(1,3,5,7),"AB"),
                 ("dense16","text",16,(1,3,5,7),"BA"),
                 ("malformed8","bad",8,(1,3,5,7),"BA"),
                 ("sparse8","text",8,(1,19,37,55),"AB"),
                 ("wide120s","large",8,(1,399,799,1195),"BA")]
    result={}
    for tag,src,n,ordinals,order in experiments:
        pair={}
        # "joint" enables the existing worker-level FFmpeg codec diagnostics.
        label="joint-"+tag
        for arm in order:
            row=lab.run(label,arm,src,indices=ordinals,requests=observe.queries(n))
            receipt=verify(lab.out/(label+"-"+arm),tag)
            events=row.pop("events",[])
            export=[e for e in events if "packet" in e]
            pick=("ms","cpu","rss","aggregate","starts","extract","decoders","decoded",
                  "verify_decoded","verify_decoders","clock_probes","images","refs","signature","registry")
            pair[arm]={key:row.get(key) for key in pick}
            pair[arm].update(verified_receipts=receipt,cache_packets=export,
                             batches=[e for e in events if "packet" not in e])
            assert row["images"]==len(ordinals) and row["refs"]==n and row["exit"]==0
            assert not any((p.get("packet",0)>1048576) for p in export)
        a,b=pair["A"],pair["B"]
        assert a["signature"]==b["signature"] and a["registry"]==b["registry"]
        for f in ("failed","ledger","track_refs","audioprobes"):
            assert a["verified_receipts"][f]==b["verified_receipts"][f]
        assert b["extract"]<=a["extract"] and b["decoders"]<=a["decoders"]
        result[tag]=dict(source=lab.oracle[src]["seal"]["source"],ordinals=ordinals,
                         arm_order=order,arms=pair)
    return dict(arms={"A":"unchanged rc.5","B":"same-task subtitle export and CDE grouped independent delivery/proof"},
                rc5=adapt.RC, evidenweft=adapt.EW, prediloom=adapt.PL,
                scope="opt-in research lane only, no q5 baseline plugin patch; 1 pair per cell",
                measurements=result)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("evidenweft",type=Path)
    p.add_argument("prediloom",type=Path)
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="q5-cde-") as tmp:
        with contextlib.redirect_stdout(sys.stderr):
            data=study(Path(tmp),args.evidenweft.resolve(),args.prediloom.resolve())
    print(json.dumps(data,indent=2))
