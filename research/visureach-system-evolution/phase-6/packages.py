"""Build two private local tarballs from pinned Git sources. Never contact a registry."""
import json
from pathlib import Path
import subprocess
import tempfile

from verify_entries import BASE, PLUGIN, check, compare, digest
from lab import AUDIT, TREES, env, git

# Both private manifests say 0.6.0. Identify the actual installed code by digest.
WORKER = "python/evidence.py"


def install(root, commit):
    root.mkdir()
    files = root / "source"
    files.mkdir()
    archive = root / "source.tar"
    subprocess.run(["git", "-C", BASE, "archive", "--format=tar", "-o", archive, commit], check=True)
    subprocess.run(["tar", "-xf", archive, "-C", files], check=True)

    def npm(*args):
        return subprocess.check_output(
            ["npm", "--offline", "--ignore-scripts", "--no-audit", "--no-fund",
             "--cache", root / "npm-cache", *args], cwd=files, env=env(), timeout=90)

    pack, = json.loads(npm("pack", "--json", "--pack-destination", root))
    check(pack["name"] == "@local/dsh-video-observer" and pack["version"] == "0.6.0", "manifest")
    tgz = root / pack["filename"]
    dest = root / "instance"
    npm("install", "--no-package-lock", "--prefix", dest, tgz)
    installed = dest / "node_modules" / pack["name"]
    paths = sorted(p.relative_to(installed).as_posix() for p in installed.rglob("*") if p.is_file())
    check(paths == sorted(item["path"] for item in pack["files"]), "installed file set")
    hashes = {}
    for path in paths:
        data = (installed / path).read_bytes()
        check(data == (files / path).read_bytes(), "installed/source mismatch")
        hashes[path] = digest(data)
    expected = git(BASE, "ls-tree", "-r", "--name-only", commit, PLUGIN).splitlines()
    check(set(expected) <= set(paths), "missing plugin file")
    receipt = dict(commit=commit, tree=git(BASE, "rev-parse", commit + ":" + PLUGIN),
                   name=pack["name"], version=pack["version"], filename=tgz.name,
                   tgz_bytes=tgz.stat().st_size, tgz_sha256=digest(tgz.read_bytes()),
                   installed_files=len(paths), manifest_sha256=digest(json.dumps(hashes, sort_keys=True).encode()),
                   installed_sha256={f: hashes[PLUGIN + "/" + f] for f in ["mcp_stdio.js", "index.js", WORKER]})
    return installed / PLUGIN, receipt


def builds(root, candidate):
    check(git(BASE, "rev-parse", AUDIT + ":" + PLUGIN) == TREES[AUDIT], "audit tree")
    check(git(BASE, "diff", "--name-only", AUDIT, candidate, "--", PLUGIN) == PLUGIN + "/" + WORKER,
          "unexpected plugin changes")
    check(git(BASE, "rev-parse", "HEAD:" + PLUGIN) == git(BASE, "rev-parse", candidate + ":" + PLUGIN)
          and not git(BASE, "status", "--porcelain", "--", PLUGIN), "source drift")
    plugins, receipts = {}, {}
    for name, commit in [("audit", AUDIT), ("candidate", candidate)]:
        plugins[name], receipts[name] = install(root / name, commit)
    return plugins, receipts


if __name__ == "__main__":
    import sys
    with tempfile.TemporaryDirectory() as folder:
        plugins, receipts = builds(Path(folder), sys.argv[1])
        result = compare(dict(**plugins, source=BASE / PLUGIN))
        print(json.dumps(dict(packages=receipts, stdio=result), indent=2))
