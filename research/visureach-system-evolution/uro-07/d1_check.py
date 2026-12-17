"""Standalone checkpoint equality, not included in paired wall."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
from worker import bind


def run(root,case):
    import d1_pairs,measurements
    from trials import NAMES,verify
    from windows import ordered
    if case=='control':
        src=root/'control.mkv'
    elif case=='298' and verify(root/(NAMES[case]+'.mp4'),case)=='matched':
        src=root/(NAMES[case]+'.mp4')
    else:
        raise ValueError('BLOCKED')
    common=None
    for slots in (0,1,2):
        args=SimpleNamespace(media=src,runtime=measurements.tree(),arm='joint')
        activate=d1_pairs.activate if not slots else lambda mode: ordered(slots)
        with patch.object(d1_pairs,'activate',activate):
            result=d1_pairs.run(args)
        if common is None:
            common=result['checks']
        if common!=result['checks']:
            raise ValueError('checkpoint mismatch')
        print(json.dumps(dict(slots=slots,**result)))


if __name__=='__main__':
    bind()
    run(Path(sys.argv[1]),sys.argv[2])
