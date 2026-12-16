"""Observe only completed fixed stages on the known private #381 task."""
import argparse
from hashlib import sha256
import json,time,resource
from pathlib import Path
KNOWN="3babf618841cea0800bd4c6bf94d86ce455cc7e53cd351f64e0a80d6598f3895"
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--seconds",type=int,default=1050)
    p.add_argument("--done-after",type=Path)
    a=p.parse_args(); found={}
    start=time.monotonic()
    with a.output.open("x",buffering=1) as out:
        while time.monotonic()-start<a.seconds:
            for f in sorted(a.scratch.glob("tmp*/stages.json")):
                try:s=json.loads(f.read_bytes())
                except (OSError,json.JSONDecodeError):continue
                names={q["label"] for q in s}
                if not ({"full","dacf"} & names):continue
                for root in f.parent.glob("q6-ew-*/c2"):
                    c=root/"manifest.json"
                    try: manifest=json.loads(c.read_bytes())
                    except (OSError,json.JSONDecodeError):continue
                    if manifest["video_sha256"]!=KNOWN:continue
                    item=found.setdefault(f.parent,dict(label=len(found),stages=set()))
                    for stage,files in (("full",("receipt.json","catalog.json","wave.json")),
                                        ("dacf",("scan.json","gap.json"))):
                        if stage not in names or stage in item["stages"]:continue
                        slots={};t=time.monotonic()
                        try:
                            for n in files:
                                raw=(root/n).read_bytes()
                                doc=json.loads(raw)
                                if n in ("receipt.json","scan.json"): doc.pop("seconds",None)
                                wire=json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
                                wire=wire.replace(str(root.parent).encode(),b"<task>")
                                slots[n]=dict(length=len(wire),sha256=sha256(wire).hexdigest())
                        except (OSError,json.JSONDecodeError):continue
                        item["stages"].add(stage)
                        print(json.dumps(dict(label=item["label"],stage=stage,source=KNOWN,
                             frames=len(manifest["pool"]),windows=manifest["analysis_windows"],
                             hashes=slots,observer_wall=time.monotonic()-t)),file=out)
            if a.done_after and a.done_after.exists():break
            time.sleep(.8)
        r=resource.getrusage(resource.RUSAGE_SELF)
        print(json.dumps(dict(observer_user_s=r.ru_utime,observer_sys_s=r.ru_stime)),file=out)
if __name__=="__main__":main()
