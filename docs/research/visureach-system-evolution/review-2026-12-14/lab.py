"""Offline research helpers. Normal execution only, no plugin entry point."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

if not __debug__:
    raise RuntimeError("run with assertions")
HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / 'mie-01/a0-a1'
W = '44bb951d51fbf0de272376a2d13255f0f52adc73'
RUNTIME = '323df669bb806984e18c25b3a75756504d646491'


def digest(b):
    return hashlib.sha256(b).hexdigest()


def ew(ref, path):
    return subprocess.check_output(['git', '-C', os.environ['EW'], 'show', ref+':'+path])


def emit(data):
    print(json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False))


def reject(reason, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as exc:
        assert str(exc) == reason, (str(exc), reason)
        return reason
    raise AssertionError('unexpected acceptance: '+reason)


def require(test, reason):
    if not test:
        raise ValueError(reason)
