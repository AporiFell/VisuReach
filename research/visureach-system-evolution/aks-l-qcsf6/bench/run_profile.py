"""Freeze measured Q6 runtime costs using the Q5 process-tree sampler unchanged."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"aks-l-qcsf5"/"bench"))
from inputs_q5 import prepare,digest
from process_meter import launch
from cases import CASES,PROTOCOL

def subtitle(folder):
    root=folder/"subtitle-data"
    root.mkdir()
    base,meta=prepare("short",root)
    srt=root/"input.srt"
    srt.write_text("1\n00:00:00,100 --> 00:00:00,650\nMoon\n\n2\n00:00:00,700 --> 00:00:01,200\nPause\n\n3\n00:00:02,000 --> 00:00:02,800\nMoon\n",encoding="utf-8")
    dst=folder/"subtitle.mkv"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-i",base,"-f","srt","-i",srt,
                    "-map","0:v:0","-map","1:s:0","-c:v","copy","-c:s","srt",
                    "-fflags","+bitexact","-map_metadata","-1",dst],check=True)
    meta.update(name="pinned-on-run-synthetic-subtitle",source=digest(dst),
                source_bytes=dst.stat().st_size)
    return dst,meta

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for n in ("ew","pl","aks","weights"):
        p.add_argument("--"+n,required=True,type=lambda v:str(Path(v).resolve()))
    p.add_argument("--only",choices=tuple(CASES),nargs="+",default=list(CASES))
    p.add_argument("--repeat",type=int,choices=range(1,4),default=1)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    pin={k:getattr(a,k) for k in ("ew","pl","aks","weights")}
    rows=[]
    with tempfile.TemporaryDirectory(prefix="q6-bench-") as t:
        folder=Path(t)
        fixtures={}
        for i in range(a.repeat):
            for key in (a.only if i%2==0 else list(reversed(a.only))):
                source=CASES[key]["source"]
                if source not in fixtures:
                    fixtures[source]=subtitle(folder) if source=="subtitle" else prepare(source,folder)
                video,info=fixtures[source]
                packet=dict(pin,protocol=PROTOCOL,case=key,video=str(video),source=info["source"],
                            first_sha256_rgb=info["first_sha256_rgb"])
                rows.append(dict(launch(HERE/"worker.py",packet,timeout_s=420),repeat=i))
                print(key,rows[-1]["cost"]["wall_ns"],file=sys.stderr,flush=True)
        payload=dict(protocol=PROTOCOL,cases={k:CASES[k] for k in a.only},
                     fixtures={key:value[1] for key,value in fixtures.items()},rows=rows)
    with a.output.open("x") as f:
        json.dump(payload,f,indent=2,sort_keys=True)
        f.write("\n")
