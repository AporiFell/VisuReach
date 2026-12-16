"""Independent recheck after shared store metadata cap was added, without changing initial pairs."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from numeric import launch,prepare,digest,strip,sha256
from processes import bench
from summary import load
from artifacts import contract


def source_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def verify(photo):
    weights=os.environ["Q5_WEIGHTS"]
    with TemporaryDirectory() as d:
        short,_=prepare("short",Path(d))
        results={}
        for arm in ["strict","fast_exact"]:
            packets=[]
            for case in ("photo","short","text","evict"):
                file=photo if case=="photo" else short
                packets.append(dict(case=case,source=source_hash(file),arm=arm,media=str(file),weights=weights))
            r=launch(Path(__file__).with_name("numeric.py"),dict(arm=arm,packets=packets,weights=weights))
            ref=next(x for x in load("numeric") if x["arm"]==arm)
            for task,stored in zip(r["tasks"],ref["tasks"],strict=True):
                outputs=task.pop("outputs")
                task["hashes"]=[digest(strip(out)) for out in outputs]
                assert task["hashes"]==[c["output"] for c in stored["rounds"]]
                assert task["batches"]==stored["batches"] and task["retained_after"]==0
                for k,v in stored["store"].items():
                    assert task["store"][k]==v
            results[arm]=r
        return dict(contract_sha256=source_hash(contract.__file__),paired=results)


if __name__=="__main__":
    import sys
    print(json.dumps(verify(Path(sys.argv[1]).resolve()),indent=1))
