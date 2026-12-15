"""Verify the inherited optional batched Rust kernel, not a runtime substitute."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE=Path(__file__).resolve().parent.parent/"aks-l-rust"/"rust"

def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()


def run(compiler):
    version=subprocess.check_output([compiler,"--version","-v"],text=True).splitlines()
    with tempfile.TemporaryDirectory(prefix="q6-rust-") as t:
        binary=Path(t)/"pilot"
        subprocess.run([compiler,"--edition=2021","-C","opt-level=3","-C","overflow-checks=yes",
                        SOURCE/"pilot.rs","-o",binary],check=True)
        proof=subprocess.check_output([sys.executable,"-B",SOURCE/"checks.py",binary],text=True,cwd=SOURCE)
        if "PASS Python+Rust 32 valid, 19 invalid cases" not in proof:
            raise ValueError("Rust parity controls did not pass")
        return dict(compiler=version,compiler_sha256=digest(compiler),
                    source_sha256=digest(SOURCE/"pilot.rs"),passing=dict(valid=32,invalid_rejected=19),
                    link_mode="isolated stdin/stdout prototype; code remains opt-in, no default scheduling or speed claim")

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("rustc",type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.rustc.resolve()),indent=2))
