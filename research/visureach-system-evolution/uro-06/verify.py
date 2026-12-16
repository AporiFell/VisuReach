"""Re-audit the URO-06 published subtree and unchanged-output Pareto gate."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

P=Path(__file__).resolve().parent
BASE="a4d4bfddc06f9798f0d14cf4dec61692d7397ffb"
TREE="21980887be27c06e14dd7bfa40be9a501f13a2b2"
def git(*a):return subprocess.check_output(["git","-C",str(P),*a],text=True).strip()
def require(v,err):
    if not v:raise ValueError(err)
def read(p):return json.loads(p.read_bytes())
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--committed",action="store_true")
    a=ap.parse_args()
    m=read(P/"MANIFEST.json")
    files={str(p.relative_to(P)):sha256(p.read_bytes()).hexdigest() for p in P.rglob("*")
           if p.is_file() and p.name!="MANIFEST.json" and "__pycache__" not in p.parts}
    require(m["baseline"]==BASE and m["baseline_tree"]==TREE,"wrong baseline")
    require(files==m["files"],"changed, missing or extra file")
    if a.committed:
        require(git("rev-parse","HEAD^")==BASE and git("rev-parse","HEAD^{tree}")!=TREE,"wrong parent")
        prefix="research/visureach-system-evolution/uro-06/"
        require(set(git("diff-tree","--no-commit-id","--name-only","-r","HEAD").splitlines())==
                {prefix+f for f in [*files,"MANIFEST.json"]},"nonresearch change")
    from sys import path
    path.insert(0,str(P/"run"))
    from evaluate import evaluate,native,IDS
    d=P/"results"
    b=read(P.parent/"uro-05/results/298-joint.json")["request"]
    r=read(d/"298-U5-replay.json")["request"]
    require(all(b[k]==r[k] for k in IDS) and native(b)==native(r),"wrong original baseline output")
    require(evaluate(d)==read(d/"SUMMARY.json"),"changed summary/replay")
    print(f"URO-06 {m['status']}: {len(files)} verified research files")
if __name__=="__main__":main()
