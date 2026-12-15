"""Actual Q6 one-shot rc.5 batch cost, with independent separately decoded oracle."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from worker import Checkpoint, Limits, ensure, sha, spec
from run_profile import launch, subtitle

ORDS=(1,3,5,7)


def measure(packet):
    media=Path(packet["video"])
    ensure(sha(media)==packet["source"],"fixture changed")
    grant=dict(task_id="q6-rc5-batch-acceptance",source=packet["source"],scope="full synthetic stream0")
    queries=[json.loads(spec("subtitle",i)["query"]) for i in range(8)]
    with Checkpoint(media,grant,allowed_root=media.parent,enable=("subtitle",),
                    ew_root=packet["ew"],pl_root=packet["pl"]) as cp:
        result=cp.batch([(i,200*i) for i in ORDS],time_base="1/1000",queries=queries,
                        limits=Limits(calls=8,observations=4,context_images=0))
        metrics=cp.stats()["subtitle"]
    images=[{k:x[k] for k in ("ordinal","pts","time_base","sha256_rgb","semantic_support")}
            for x in result["originals"]]
    ensure(len(images)==4 and len(result["queries"])==8 and metrics["track_refs"]==8
           and metrics["statistics"]["extract"]==1 and metrics["statistics"]["decoders"]==2
           and result["context_disclosures"]==0,"wrong grouped execution path")
    ensure([x["sha256_rgb"] for x in images]==packet["pixel_oracle"],"independent RGB mismatch")
    return dict(host=result["host"],status=result["status"],source=result["source"],
                queries=len(result["queries"]),originals=images,metrics=metrics)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--worker",action="store_true")
    p.add_argument("--ew",type=Path)
    p.add_argument("--pl",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.worker:
        print(json.dumps(measure(json.load(sys.stdin))))
    elif not all((a.output,a.ew,a.pl)):
        p.error("requires --ew --pl --output")
    else:
        # process_meter.launch expects a plain Python entry; a tiny isolated
        # launcher imports this file and does not alter source media or bindings.
        with tempfile.TemporaryDirectory(prefix="q6-batch-profile-") as t:
            folder=Path(t)
            video,meta=subtitle(folder)
            selection="+".join(f"eq(n\\,{i})" for i in ORDS)
            raw=subprocess.check_output(["ffmpeg","-v","error","-i",video,"-vf","select="+selection,
                     "-fps_mode","passthrough","-frames:v","4","-pix_fmt","rgb24","-f","rawvideo","-"])
            size=meta["width"]*meta["height"]*3
            ensure(len(raw)==size*4,"incomplete expected RGB")
            packet=dict(video=str(video),source=meta["source"],ew=str(a.ew.resolve()),pl=str(a.pl.resolve()),
                        pixel_oracle=[hashlib.sha256(raw[i*size:(i+1)*size]).hexdigest() for i in range(4)])
            entry=folder/"batch_worker.py"
            entry.write_text("import json,sys\nsys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+
                             ")\nfrom batch_profile import measure\nprint(json.dumps(measure(json.load(sys.stdin))))\n")
            row=launch(entry,packet)
        with a.output.open("x") as f:
            json.dump(row,f,indent=2,sort_keys=True)
            f.write("\n")
