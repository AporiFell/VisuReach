"""Reduce D1 completion payload, without changing foreground or publication order."""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import inspect
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

import d1_fast
import windows

ORIGINAL = windows.ordered
PIN = '3cd9b3011695e7be42fadf9f102d3d1d66421097779925d835e074e01de6e95e'


def split(nominate):
    # Keep the real U6 closure extraction and its EW and nominator guards.
    native, consume = windows.d1_ordered.split_nomination(nominate)
    shared = consume.__globals__
    if not isinstance(shared['counts'], Counter) or type(shared['forecasts']) is not list:
        raise TypeError('unexpected consumer state')

    def project(frames, source, disabled):
        # Run the exact projection with local destinations. Native arrays,
        # foreground candidates and comparisons die before Future publication.
        import types
        counts, forecasts = Counter(), []
        local = types.FunctionType(consume.__code__, dict(shared, counts=counts, forecasts=forecasts))
        proposals, _, _ = local(frames, native(frames, source, disabled=disabled))
        return proposals, forecasts, counts

    def merge(unused, result):
        proposals, forecasts, counts = result
        shared['counts'].update(counts)
        shared['forecasts'].extend(forecasts)
        return (proposals,)
    return project, merge


@contextmanager
def compact(workers, rgb_limit=384<<20, result_limit=512<<20):
    if sha256(Path(windows.__file__).read_bytes()).hexdigest() != PIN:
        raise ValueError('unexpected window ledger')
    # Patch only the generator source of the private worker. The original
    # module file and D1 checks remain intact, including guards on raw bytes.
    original = ORIGINAL
    src = dedent(inspect.getsource(original))
    src = d1_fast.change(src, "    ns=dict(ThreadPoolExecutor=Pool,queue=queue)",
        """    src=d1_fast.change(src,'native,consume = split_nomination(nominate)',
                            'native,consume = project_split(nominate)')
    src=d1_fast.change(src,'return frames,result,tls.data','return None,result,tls.data')
    ns=dict(ThreadPoolExecutor=Pool,queue=queue,project_split=split)""")
    ns = dict(vars(windows), split=split)
    exec(compile(src,'<U8 ordered>','exec'),ns)
    with ns['ordered'](workers,rgb_limit,result_limit) as stats:
        stats['compact']=True
        yield stats
