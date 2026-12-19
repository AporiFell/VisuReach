"""Independent draw from the immutable archive, with no access to QA labels."""
import inspect
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'shared-02'))
import heldout02 as h

BASE = '78c402cb3aa24ed50a52065d89efbbeb21331202'


def exposed(stem):
    p = subprocess.run(['git','grep','-q','-F','-e',stem,BASE,'--',':(top)research'])
    if p.returncode not in (0,1):
        raise RuntimeError('history unavailable')
    return p.returncode == 0


if __name__ == '__main__':
    code = inspect.getsource(h.get)
    assert code.count('6<<20') == 1
    h.CAP = 32 << 20
    scope = dict(vars(h), used_here=exposed, SEED='Shared-04-cold:2026-12-19', CAP=32<<20)
    exec(compile(code.replace('6<<20','30<<20'), '<bounded cold holdout>', 'exec'), scope)
    scope['get'](Path(sys.argv[1]))
