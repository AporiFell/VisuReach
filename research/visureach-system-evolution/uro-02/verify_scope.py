"""Verify URO-02's file list and protected QCSF-6/product Git trees."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BASE = "960f806af62e8410dd8e60a48c29f384caa1001d"
Q6 = "research/visureach-system-evolution/aks-l-qcsf6"
PLUGIN = "video_observer_offline060"
EXCLUDED = {".DS_Store", "__pycache__", ".pytest_cache"}


def git(*args):
    return subprocess.check_output(["git","-C",REPO,*args], text=True).strip()


def main(write):
    manifest = HERE / "MANIFEST.json"
    hashes = {
        p.relative_to(HERE).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in HERE.rglob("*")
        if p.is_file() and p != manifest and not any(x in EXCLUDED for x in p.parts)
    }
    current = git("rev-parse", "HEAD")
    for path in (Q6, PLUGIN):
        if git("rev-parse", f"{current}:{path}") != git("rev-parse", f"{BASE}:{path}"):
            raise SystemExit(f"protected baseline tree changed: {path}")
        if git("status", "--short", "--untracked-files=all", "--", path):
            raise SystemExit(f"protected worktree changed: {path}")
    if current != BASE:
        if git("show", "-s", "--format=%P", current) != BASE:
            raise SystemExit("expected one URO-02 commit directly on the exact baseline")
        prefix = HERE.relative_to(REPO).as_posix() + "/"
        if any(not row.startswith(prefix) for row in git("diff", "--name-only", BASE, current).splitlines()):
            raise SystemExit("URO-02 commit modified paths outside its research directory")
    q6 = json.loads((REPO / Q6 / "CHECKPOINT.json").read_bytes())
    if q6["status"] != "PARTIAL":
        raise SystemExit("unexpected checkpoint acceptance status")
    result = {"format":"uro-02-research-v1", "baseline":BASE, "qcsf6_status":"PARTIAL",
              "acceptance_changed":False, "files_sha256":dict(sorted(hashes.items()))}
    if write:
        manifest.write_text(json.dumps(result, indent=2) + "\n")
    elif json.loads(manifest.read_bytes()) != result:
        raise SystemExit("URO-02 manifest mismatch")
    print(f"Verified {len(hashes)} research files; QCSF-6 unchanged and PARTIAL.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
