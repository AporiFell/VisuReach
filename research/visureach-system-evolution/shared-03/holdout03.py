"""Select the first unexposed ranked member on the pinned archive, without labels."""
import inspect
from pathlib import Path
import subprocess
import sys

import heldout02 as h
from adaptive import insert_once

BASE = '387196564f1cfb7b6b3c15b2a8bf50c00f7c4737'


def known(stem):
    r = subprocess.run(['git', 'grep', '-q', '-F', stem, BASE, '--',
                        ':(top)research/visureach-system-evolution'])
    if r.returncode not in (0, 1):
        raise RuntimeError('cannot check historical exposure')
    return r.returncode == 0


if __name__ == '__main__':
    code = insert_once(inspect.getsource(h.get), '6<<20', '10<<20')
    env = dict(vars(h), used_here=known, SEED='Shared-03-independent:2026-12-19')
    exec(compile(code, '<same archive reader, 10 MiB ceiling>', 'exec'), env)
    env['get'](Path(sys.argv[1]))
