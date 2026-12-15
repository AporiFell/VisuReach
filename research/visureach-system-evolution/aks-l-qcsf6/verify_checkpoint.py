"""Verify the research artifact manifest; do not create or move Git refs."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(["git","-C",REPO,*args],text=True).strip()

def verify(strict=False):
    p=HERE/"CHECKPOINT.json"
    m=json.loads(p.read_bytes())
    if m["format"]!="qcsf6-checkpoint-v1":
        raise ValueError("unknown checkpoint contract")
    actual={f.relative_to(HERE).as_posix():sha(f) for f in HERE.rglob("*")
            if f.is_file() and f!=p and not any(x in {"__pycache__",".DS_Store"} for x in f.parts)}
    if actual!=m["files_sha256"]:
        keys=sorted(k for k in actual.keys()|m["files_sha256"].keys() if actual.get(k)!=m["files_sha256"].get(k))
        raise ValueError("path or digest changed: "+", ".join(keys))
    if git("rev-parse",m["baseline"]+":video_observer_offline060")!=git("rev-parse","HEAD:video_observer_offline060"):
        raise ValueError("baseline original host tree changed")
    path=p.relative_to(REPO)
    try:
        exact=sha(p)==hashlib.sha256(subprocess.check_output(
            ["git","-C",REPO,"show","HEAD:"+path.as_posix()],stderr=subprocess.DEVNULL)).hexdigest()
    except subprocess.CalledProcessError:
        exact=False
    if strict and m["status"]!="COMPLETE":
        raise ValueError("formal gate not passed: "+", ".join(m["blocking_gaps"]))
    return dict(status=m["status"],files=len(actual),validated_commit=git("rev-parse","HEAD") if exact else None)

if __name__=="__main__":
    a=ArgumentParser(description=__doc__)
    a.add_argument("--require-complete",action="store_true")
    print(json.dumps(verify(a.parse_args().require_complete),indent=2))
