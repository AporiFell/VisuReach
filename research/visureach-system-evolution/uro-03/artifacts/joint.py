"""A single Q6 owner: strict or whole-batch CLIP + full EW + verified original."""
from bench import BIG, HERE, ReuseCheckpoint, moving, worker, launch
from runtime.lifecycle import Pool, Guarded
from tempfile import TemporaryDirectory
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import os
import json


class Integrated(ReuseCheckpoint, Guarded):
    """Cooperative dispatch, independent raster and vector quotas per owner."""


def run(packet):
    import cv2  # bind PNG support before decord imports its codec stack; charged in both arms
    weights = Path(os.environ["Q5_WEIGHTS"])
    pool = Pool(weights,resident=False)
    control = packet["cap"] is None
    policy = "strict" if control else "fast_exact"
    options = dict(pool=pool,weights=weights,policy=policy,vector_cap=1<<20)
    try:
        result=worker(**packet,model=(Guarded if control else Integrated,options))
        assert pool.bundle is None and result["evolution"]==28
        assert result["lifecycle"]["loads"]==1
        result.update(policy=policy,model_dropped=True)
        return result
    finally:
        pool.close()


def main():
    rows = []
    with TemporaryDirectory() as folder:
        path = moving(Path(folder)/"moving.mkv")
        oracle = sha256(subprocess.check_output(["ffmpeg","-v","error","-noautorotate",
            "-i",path,"-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"])).hexdigest()
        for cap in (None,BIG,BIG,None):
            row=launch(HERE/"joint.py",dict(path=str(path),case="mixed",cap=cap,oracle=oracle))
            assert row["analysis_plane_outputs"]==(119 if cap is None else 51)
            assert len(row["batches"])==6 and sum(b["hit"] for b in row["batches"])==(0 if cap is None else 3)
            print(row["policy"],row["cost"]["wall_ns"],row["semantic"],file=sys.stderr,flush=True)
            if rows:
                assert rows[0]["checks"]==row["checks"], (rows[0]["checks"],row["checks"])
            rows.append(row)
    print(json.dumps(rows,sort_keys=True,indent=2))


if __name__=="__main__":
    if "--suite" in sys.argv:
        main()
    else:
        print(json.dumps(run(json.load(sys.stdin))))
