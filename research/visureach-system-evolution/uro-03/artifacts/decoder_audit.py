"""Diagnostic rerun, not timed. FFREPORT for Python-launched EW FFmpeg only."""
import json
from pathlib import Path
import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from hashlib import sha256
from bench import BIG, moving, worker, wire

def trace_one(packet):
    logs = []
    start = subprocess.Popen.__init__
    with TemporaryDirectory() as folder:
        def observe(self,args,*rest,**kw):
            if (isinstance(args,(list,tuple)) and Path(args[0]).name=="ffmpeg"
                    and "rawvideo" in args and "-i" in args
                    and str(args[args.index("-i")+1])==packet["path"]):
                log = Path(folder)/f"decode-{len(logs)}.log"
                lane = ("legacy-index" if "-/filter:v" in args else
                        "roi-rgb" if "-frames:v" in args else "global-bgr")
                logs.append((log,lane))
                kw["env"]=dict(kw.get("env") or os.environ,FFREPORT=f"file={log}:level=40")
            return start(self,args,*rest,**kw)
        with patch.object(subprocess.Popen,"__init__",observe):
            row=worker(**packet)
        out=[]
        for log,lane in logs:
            text=log.read_text()
            m=re.search(r"Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors",text)
            n=re.search(r"Output stream #0:0 \(video\): (\d+) frames encoded",text)
            assert m and n and int(m[3])==0, text[-1200:]
            out.append(dict(lane=lane,packets=int(m[1]),decoded=int(m[2]),emitted=int(n[1])))
        assert sum(s["emitted"] for s in out)==row["analysis_plane_outputs"]
        return dict(case=packet["case"],cap=packet["cap"],source=row["checks"]["source"],legs=out,
                    check_sha256=sha256(wire(row["checks"])).hexdigest(),
                    total_decoded=sum(s["decoded"] for s in out),
                    total_emitted=sum(s["emitted"] for s in out))


def main():
    rows = []
    with TemporaryDirectory() as folder:
        normal = moving(Path(folder)/"moving.mkv")
        wide = Path(folder)/"wide.mkv"
        subprocess.run(["ffmpeg","-v","error","-i",normal,"-vf","setpts=N*3.5/TB","-r","2/7",
                        "-fps_mode","cfr","-c:v","ffv1","-threads","1","-fflags","+bitexact",wide],check=True)
        for path,case in [(normal,"mixed"),(wide,"wide")]:
            oracle=sha256(subprocess.check_output(["ffmpeg","-v","error","-noautorotate",
                "-i",path,"-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"])).hexdigest()
            for cap in (None,BIG):
                packet=dict(path=str(path),case=case,cap=cap,oracle=oracle)
                row=json.loads(subprocess.check_output([sys.executable,"-B",__file__,"--child"],
                                                      input=wire(packet)))
                rows.append(row)
            assert rows[-1]["check_sha256"]==rows[-2]["check_sha256"]
    print(json.dumps(rows,sort_keys=True,indent=2))


if __name__=="__main__":
    if "--child" in sys.argv:
        print(json.dumps(trace_one(json.load(sys.stdin))))
    else:
        main()
