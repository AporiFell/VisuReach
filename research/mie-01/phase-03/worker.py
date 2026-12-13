"""Deterministic, byte-budgeted subprocess fixture. No model or media."""
from collections import OrderedDict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

UNIT = 1024 * 1024
CAP = 2 * UNIT
CLOCK = time.perf_counter_ns


def serve():
    cache = OrderedDict()
    active = waiting = None
    for raw in sys.stdin:
        op, ident = json.loads(raw)
        state = 'ok'
        more = {}
        if op == 'push':
            if active is None:
                active = ident
            elif waiting is None:
                waiting = ident
            else:
                state = 'busy'
        elif op == 'drop':
            if ident == active:
                active, waiting = waiting, None
                state = 'cancelled_active'
            elif ident == waiting:
                waiting = None
                state = 'cancelled_waiting'
            else:
                state = 'absent'
        elif op == 'commit':
            assert ident == active and active is not None
            key = ident.split('/')[0]
            size = 3*UNIT if key == 'large' else UNIT
            if size > CAP:
                state = 'denied_budget'
            else:
                t = CLOCK()
                loaded = key not in cache
                victim = None
                if loaded:
                    if len(cache) == 2:
                        victim, _ = cache.popitem(last=False)
                        del _
                    cache[key] = bytes([ord(key)]) * size
                cache.move_to_end(key)
                allocation_ns = CLOCK()-t
                result = sha256(cache[key] + ident.encode()).hexdigest()
                if ident.endswith('/fault'):
                    # Exit before publishing a result, without touching any external job.
                    return 17
                more = dict(loaded=loaded, evicted=victim, allocation_ns=allocation_ns, result=result)
            active, waiting = waiting, None
        elif op != 'inspect':
            raise ValueError(op)
        used = sum(map(len, cache.values()))
        assert used <= CAP
        print(json.dumps(dict(state=state, active=active, waiting=waiting, keys=list(cache),
                              bytes=used, **more)), flush=True)
    return 0


class Process:
    def __init__(self):
        self.child = subprocess.Popen([sys.executable, '-B', __file__, 'serve'],
                                      text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def ask(self, op, ident=''):
        self.child.stdin.write(json.dumps([op, ident])+'\n')
        self.child.stdin.flush()
        raw = self.child.stdout.readline()
        if not raw:
            assert self.child.wait(timeout=5) == 17
            return {'state': 'lost_before_commit'}
        return json.loads(raw)

    def close(self):
        self.child.stdin.close()
        code = self.child.wait(timeout=5)
        self.child.stdout.close()
        return code


def control():
    states = []
    proc = Process()

    def check(op, ident, expected):
        rec = proc.ask(op, ident)
        assert rec['state'] == expected
        if op != 'commit' or expected != 'ok':
            assert 'result' not in rec
        states.append([op, ident, rec])
        return rec

    assert not check('inspect', '', 'ok')['keys']
    check('push', 'A/1', 'ok')
    check('push', 'B/2', 'ok')
    check('push', 'C/3', 'busy')
    check('drop', 'B/2', 'cancelled_waiting')
    check('push', 'C/3', 'ok')
    rec = check('drop', 'A/1', 'cancelled_active')
    assert rec['active'] == 'C/3' and rec['bytes'] == 0
    check('commit', 'C/3', 'ok')
    check('push', 'large/4', 'ok')
    assert check('commit', 'large/4', 'denied_budget')['keys'] == ['C']
    check('push', 'B/fault', 'ok')
    check('commit', 'B/fault', 'lost_before_commit')
    assert proc.close() == 17
    proc = Process()
    assert not check('inspect', '', 'ok')['keys']
    check('push', 'B/retry', 'ok')
    rec = check('commit', 'B/retry', 'ok')
    assert rec['loaded'] and rec['result'] == sha256(b'B'*UNIT+b'B/retry').hexdigest()
    assert proc.close() == 0
    return states


def sequence(resident):
    rows = []
    t = CLOCK()
    proc = None
    for i, key in enumerate('AABACBAA'):
        ident = f'{key}/{i}'
        start = CLOCK()
        if proc is None:
            proc = Process()
        assert proc.ask('push', ident)['active'] == ident
        rec = proc.ask('commit', ident)
        if not resident:
            assert proc.close() == 0
            proc = None
        rec['wall_ns'] = CLOCK()-start
        rows.append(rec)
    if resident:
        assert proc.close() == 0
    elapsed = CLOCK()-t
    if resident:
        assert [r['evicted'] for r in rows if r['evicted']] == ['B', 'A', 'C']
    return dict(mode='resident' if resident else 'fresh', wall_ns=elapsed, rows=rows)


def study():
    controls = control()
    pairs = []
    for i in range(5):
        pair = [sequence(x) for x in ([False, True] if i%2 == 0 else [True, False])]
        assert [r['result'] for r in pair[0]['rows']] == [r['result'] for r in pair[1]['rows']]
        pairs.append(pair)
    print(json.dumps(dict(script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                          byte_cap=CAP, controls=controls, pairs=pairs), indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if sys.argv[1:] == ['serve']:
        raise SystemExit(serve())
    study()
