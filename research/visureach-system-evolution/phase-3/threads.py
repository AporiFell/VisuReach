"""Matched cold-only follow-up to the CPU increase observed with two slots."""
from pathlib import Path
from tempfile import TemporaryDirectory

from bench import emit
from common_lab import check, child, digest, fixture
from pipeline import signatures


def sweep(root):
    source = fixture(root / "media", True)
    emit(long=digest(source.read_bytes()))
    modes = ["base", "base-cv1", "two", "two-cv1"]
    truth = None
    for i in range(len(modes)):
        for mode in modes[i:] + modes[:i]:
            with TemporaryDirectory(dir=root) as temp:
                out = Path(temp)
                row = child("pipeline.py", source, out, mode)
                result = signatures(out)
                truth = truth or result
                check(result == truth, "changing OpenCV threads altered an output")
                emit(group="threads", trial=i+1, mode=mode, state="cold", **row)


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        sweep(Path(temp))
