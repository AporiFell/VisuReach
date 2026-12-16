"""Verify the complete published URO-05 research subtree and pinned parent."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

D=Path(__file__).resolve().parent
BASE="ca9e9e73269c5d13defd5b8045ef1562400c3f58"
def git(*args):
    return subprocess.check_output(["git","-C",str(D),*args],text=True).strip()
def require(ok,error):
    if not ok: raise ValueError(error)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--committed",action="store_true"); a=p.parse_args()
    doc=json.loads((D/"MANIFEST.json").read_bytes())
    expected=doc["files"]
    files={str(f.relative_to(D)):sha256(f.read_bytes()).hexdigest()
           for f in D.rglob("*") if f.is_file() and f.name!="MANIFEST.json" and "__pycache__" not in f.parts}
    require(expected==files,"missing, changed, or extra research file")
    require(doc["baseline"]==BASE,"wrong baseline lock")
    if a.committed:
        require(git("rev-parse","HEAD^")==BASE,"wrong parent")
        names=git("diff-tree","--no-commit-id","--name-only","-r","HEAD").splitlines()
        prefix="research/visureach-system-evolution/uro-05/"
        require(set(names)=={prefix+n for n in (*files,"MANIFEST.json")},"changes outside research bundle")
    import sys
    sys.path.insert(0,str(D/"diagnostics"))
    from summarize import summary
    require(summary()==json.loads((D/"results"/"SUMMARY.json").read_bytes()),"headline mismatch")
    print(f"URO-05: {len(files)} files verified; {doc['status']}")
if __name__=="__main__":main()
