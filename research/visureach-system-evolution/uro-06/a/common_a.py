"""Optional compute-only ablations, entered AFTER U5/A/B/C activate().

Existing A remains frozen. All switches default ON. Do not combine with a
second rewrite of paged.build; separate, process-isolated workers only.
"""
from contextlib import contextmanager
from hashlib import sha256
import inspect
from pathlib import Path
from unittest.mock import patch

import optimized_a as a
import lifecycle as u5
import paged


@contextmanager
def compute(*, prefix=True, spatial=True, tracks=True):
    if not all(type(x) is bool for x in (prefix, spatial, tracks)):
        raise ValueError('boolean switches required')
    if sha256(Path(u5.__file__).read_bytes()).hexdigest()!=a.U5:
        raise ValueError('wrong lifecycle pin')
    env = paged.build.__globals__
    if env is vars(paged) or env.get('mode')!='stream':
        raise ValueError('enter one active URO-05 joint storage adapter first')
    base = env['rewrite']
    if isinstance(env['disk'],a.Memory):
        # A already injects prefix/tracks. Rebuild from its captured U5
        # rewrite, keeping only A's memory adapter. No double transformations.
        base = inspect.getclosurevars(base).nonlocals['original']
    elif env['change'] is not paged.change:
        raise ValueError('unsupported spatial override')

    def rewrite(src,disk,mode,change):
        src = base(src,disk,mode,change)
        if prefix:
            import pair_probe
            if sha256(Path(pair_probe.__file__).read_bytes()).hexdigest()!=a.PROBE:
                raise ValueError('wrong prefix probe pin')
            disk.prep,disk.tail = pair_probe.split()
            src = change(src,'arms["R1"] = relation_rows(plain, a, b, None, None, fit)',
                         'arms["R1"] = disk.tail(disk.prep(plain), a, b, None, None, fit)')
            src = change(src,'            for arm in ("R3", "R4"):\n                if arm not in active_arms:',
                         '            ranked = None\n            for arm in ("R3", "R4"):\n                if arm not in active_arms:')
            src = change(src,'                        arms[arm] = relation_rows(coherent, a, b, reference if arm == "R4" else None, hulls, fit)',
                         '''                        if ranked is None:
                            ranked = disk.prep(coherent)
                            disk.stats["group_prefixes"] += 1
                        else:
                            disk.stats["group_prefix_hits"] += 1
                        arms[arm] = disk.tail(ranked, a, b, reference if arm == "R4" else None, hulls, fit)''')
        if tracks:
            src = change(src,'                    dirty_by_win[win].setdefault(pair_key, {})["tracks"] = [_encode_tracks(a, b, error, methods), counts]',
                         '                    disk.stats["dead_track_encodings_avoided"] += 1')
        return src

    env['disk'].stats['compute_switches'] = dict(prefix=prefix,spatial=spatial,tracks=tracks)
    with patch.dict(env, rewrite=rewrite, change=a.spatial_change if spatial else paged.change):
        yield
