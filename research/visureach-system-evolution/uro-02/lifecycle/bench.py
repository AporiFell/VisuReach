"""Paired complete Q6 process controls. Fixtures and separate oracle outside worker."""
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from leases import VSE, HERE, EW
from test_checkpoint import moving
sys.path.insert(0,str(VSE/"aks-l-qcsf5"/"bench"))
from process_meter import launch

FULL = 4 << 20
ONE = 9 * 320 * 192 * 3


def wide(video):
    target = video.with_name("wide.mkv")
    subprocess.run(["ffmpeg","-v","error","-i",video,"-vf",
                     "setpts=N*3.5/TB","-r","2/7","-fps_mode","cfr",
                    "-c:v","ffv1","-threads","1","-fflags","+bitexact",target],check=True)
    return target


def logical(row):
    return [row["source"],row["status"],row["verified_rgb"],row["support"],row["mcp_originals"],
            [{k:v for k,v in c.items() if k!="emitted"} for c in row["calls"]]]


def main():
    import numpy, cv2, psutil
    results = dict(EW=EW, baseline="960f806af62e8410dd8e60a48c29f384caa1001d",
                   python=platform.python_version(), numpy=numpy.__version__, cv2=cv2.__version__,
                   psutil=psutil.__version__,
                   ffmpeg=subprocess.check_output(["ffmpeg","-version"],text=True).splitlines()[0],
                   node=subprocess.check_output(["node","--version"],text=True).strip(),rows=[])
    with TemporaryDirectory() as folder:
        normal = moving(Path(folder)/"moving.mkv")
        sparse = wide(normal)
        for case,caps,emitted in [
            ("repeat",[None,FULL,FULL,None,1],{None:68,FULL:17,1:68}),
            ("once",[FULL,None],{None:17,FULL:17}),
            ("wide",[None,FULL,ONE],{None:43,FULL:17,ONE:34})]:
            path = sparse if case=="wide" else normal
            oracle = sha256(subprocess.check_output(["ffmpeg","-v","error","-noautorotate",
                "-i",path,"-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"])).hexdigest()
            reference = None
            for cap in caps:
                row = launch(HERE/"worker.py",dict(path=str(path),case=case,cap=cap))
                print(case,cap,row["emitted"],row["cost"]["wall_ns"],file=sys.stderr,flush=True)
                assert row["verified_rgb"] == oracle and row["status"] == "UNKNOWN"
                assert row["support"] == emitted[None] and row["emitted"] == emitted[cap]
                assert sum(c["computed"] for c in row["calls"]) == {"repeat":12,"once":3,"wide":15}[case]
                if reference is None:
                    reference = logical(row)
                assert logical(row) == reference, (logical(row),reference)
                results["rows"].append(row)
    print(json.dumps(results,indent=2,sort_keys=True))


if __name__ == "__main__":
    main()
