"""Check only the dependencies exercised here; not a Q6 acceptance check."""
import hashlib
import json
import os
import platform
import shutil
from importlib.metadata import version
from pathlib import Path

here = Path(__file__).resolve().parent
lock = json.loads((here.parents[1] / "aks-l-qcsf6/environment.lock.json").read_bytes())
actual = json.loads((here / "env.json").read_bytes())
assert lock["python"] == actual["python"] == platform.python_version()
assert lock["execution"] == actual["flags"] == {k: os.environ[k] for k in actual["flags"]}
assert lock["clip"]["revision"] == actual["revision"]
for name, value in actual["packages"].items():
    assert version(name) == value, name
    if lock["python_packages"].get(name):
        assert value == lock["python_packages"][name], name
for name, checksum in actual["tools"].items():
    assert checksum == lock["tools"][name]["sha256"]
    assert hashlib.sha256(Path(shutil.which(name)).read_bytes()).hexdigest() == checksum
for name, checksum in lock["clip"]["files"].items():
    with (Path(os.environ["Q5_WEIGHTS"]) / name).open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == checksum
print("Verified recorded dependencies and CLIP assets; CPU family and OS are not enforced.")
