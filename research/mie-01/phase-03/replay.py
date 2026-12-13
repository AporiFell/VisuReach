"""Compare two independent timing runs without requiring equal performance."""
import json
from pathlib import Path
import sys

from summarize import summarize
from contextlib import redirect_stdout


def verify(second, worker):
    with redirect_stdout(sys.stderr):
        summarize(second, worker)
    first = json.loads(Path('pcm-receipts.json').read_text())
    for key in ('script_sha256', 'source', 'clock', 'epochs', 'oracle', 'no_halo_controls'):
        assert first[key] == second[key], key
    data = []
    for a, b in zip(first['runs'], second['runs'], strict=True):
        assert (a['pair'], a['arm']) == (b['pair'], b['arm'])
        delta = []
        for x, y in zip(a['rows'], b['rows'], strict=True):
            assert x['receipt'] == y['receipt'] and x['reference_sha256'] == y['reference_sha256']
            delta.append([y['receipt'], y['wall_ns'], y['cpu_us']])
        data.append(dict(pair=b['pair'], arm=b['arm'], times=delta,
                         peaks_kib=b['peak_kib_self_and_max_child'], probe_ns=b['probe_ns'], hash_ns=b['hash_ns']))
    return dict(fields=['receipt','wall_ns','cpu_us'], runs=data, source=second['source'],
                start_exit_ns=second['start_exit_ns'], worker_pairs=worker['pairs'])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(verify(*(json.loads(Path(p).read_bytes()) for p in sys.argv[1:])), indent=2))
