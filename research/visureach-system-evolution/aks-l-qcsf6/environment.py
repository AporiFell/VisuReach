"""Capture/verify explicit execution pins; no auto-install, network or media reads."""
from argparse import ArgumentParser
import hashlib
from importlib.metadata import PackageNotFoundError,version
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
BASE="6418af99c405e810a7e84f4d4a66b6938c93892f"
EW="323df669bb806984e18c25b3a75756504d646491"
PL="9e212088c930bce2e02d24ef74dbc337ab0a0726"
RC5="9b3a8d97fe67678a9011972bb0f298f8e5470bbf"
AKS="b0b8a58fedf1d05d78151e2969cecde60e83721d"
PKGS=("numpy","Pillow","opencv-python-headless","torch","transformers","decord",
      "tokenizers","huggingface-hub","psutil","scikit-image","regex","safetensors",
      "requests","filelock","typing-extensions","packaging","scipy","tqdm","fsspec",
      "jinja2","networkx","sympy","mpmath","PyYAML","python-dateutil")


def sha(p):
    with Path(p).open("rb") as h:
        return hashlib.file_digest(h,"sha256").hexdigest()


def git(p,*args):
    return subprocess.check_output(["git","-C",p,*args],text=True).strip()


def exact(repo,commit):
    if git(repo,"rev-parse","HEAD")!=commit or git(repo,"status","--porcelain","--untracked-files=all"):
        raise ValueError("external dependency must be an exact clean checkout")
    return dict(commit=commit,tree=git(repo,"rev-parse","HEAD^{tree}"))


def executable(command,flags):
    path=shutil.which(command)
    if path is None:
        return None
    d=subprocess.check_output([path,*flags],text=True,stderr=subprocess.STDOUT).splitlines()
    return dict(version=d[0],sha256=sha(path))


def capture(args):
    sys.path.insert(0,str(HERE.parent/"aks-l-qcsf"))
    import aks_clip
    import selector
    check=aks_clip.check_assets(args.weights)
    binary=selector.checked(args.aks,"frame_select.py")
    ak=Path(args.aks).resolve()/"frame_select.py"
    assert ak.is_file() and check.is_dir()
    packages={}
    for p in PKGS:
        try:
            packages[p]=version(p)
        except PackageNotFoundError:
            packages[p]=None
    current=git(REPO,"rev-parse","HEAD:video_observer_offline060")
    original=git(REPO,"rev-parse",BASE+":video_observer_offline060")
    if current!=original or git(REPO,"status","--porcelain","--untracked-files=all","--","video_observer_offline060"):
        raise ValueError("original VisuReach host differs from the audited source")
    return dict(format="qcsf6-environment-v1",baseline=BASE,
                architecture=platform.machine(),system=platform.system(),python=platform.python_version(),
                python_sha256=sha(sys.executable),python_packages=packages,
                tools={k:executable(k,opts) for k,opts in
                       (("node",("--version",)),("ffmpeg",("-version",)),("ffprobe",("-version",)))},
                primary_plugin_tree=original,rc5=dict(commit=RC5,plugin_tree=git(REPO,"rev-parse",RC5+":video_observer_offline060")),
                evidenweft=exact(args.ew,EW),prediloom=exact(args.pl,PL),
                aks=dict(commit=AKS,selector_sha256=sha(ak)),
                clip=dict(repository=aks_clip.MODEL,revision=aks_clip.REV,files=aks_clip.LOCK),
                execution=dict(OMP_NUM_THREADS="2",MKL_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",
                               HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",TOKENIZERS_PARALLELISM="false"))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("ew","pl","aks","weights"):
        p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--check",type=Path)
    a=p.parse_args()
    env=capture(a)
    if a.check:
        want=json.loads(a.check.read_bytes())
        if env!=want:
            raise SystemExit("pins changed: "+", ".join(sorted(k for k in env if env[k]!=want.get(k))))
        print("Verified exact software versions and locked assets")
    else:
        print(json.dumps(env,indent=2,sort_keys=True))
