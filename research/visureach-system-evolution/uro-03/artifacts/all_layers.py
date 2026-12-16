"""Final two-arm integration smoke: native clock + EW + ordered CLIP."""
from joint import (BIG, HERE, Pool, Guarded, Integrated, moving, worker, launch, Path,
                   TemporaryDirectory, sha256, subprocess, os, sys, json)
from seek.route import LazyCheckpoint


class Reference(LazyCheckpoint, Guarded):
    """Address planner, eager native index, stock EW, strict semantic batches."""


class AllLayers(LazyCheckpoint, Integrated):
    """Address planner, leased clock, lazy native index, EW and CLIP stores."""


def child(packet):
    import cv2
    weights = Path(os.environ["Q5_WEIGHTS"])
    pool = Pool(weights,resident=False)
    active = packet["cap"] is not None
    options = dict(pool=pool,weights=weights,policy="fast_exact" if active else "strict",
                   vector_cap=1<<20,addresses=[0,4,8,12,16],lazy=active,share=active,key_hint=active)
    try:
        row=worker(**packet,model=(AllLayers if active else Reference,options))
        assert pool.bundle is None and row["evolution"]==28 and row["lifecycle"]["loads"]==1
        assert len(row["native"]["decoded"])==2 and row["native"]["index_starts"]==int(not active)
        assert row["native"]["starts"].count("imported_clock")==int(active)
        receipt,=row["attest"]
        assert receipt["rgb"]==packet["oracle"] and receipt["pts"]==0
        row.update(policy=options["policy"],model_dropped=True)
        return row
    finally:
        pool.close()


def suite():
    rows=[]
    with TemporaryDirectory() as folder:
        path=moving(Path(folder)/"moving.mkv")
        oracle=sha256(subprocess.check_output(["ffmpeg","-v","error","-noautorotate",
            "-i",path,"-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"])).hexdigest()
        for cap in (None,BIG):
            row=launch(HERE/"all_layers.py",dict(path=str(path),case="mixed",cap=cap,oracle=oracle))
            print(row["policy"],row["cost"],file=sys.stderr,flush=True)
            assert row["analysis_plane_outputs"]==(119 if cap is None else 51)
            assert row["semantic"]["image_encodings"]==(18 if cap is None else 9)
            assert row["semantic"]["field_pairs"]==36
            rows.append(row)
    assert rows[0]["checks"]==rows[1]["checks"]
    print(json.dumps(rows,sort_keys=True,indent=2))


if __name__=="__main__":
    if "--suite" in sys.argv:
        suite()
    else:
        print(json.dumps(child(json.load(sys.stdin))))
