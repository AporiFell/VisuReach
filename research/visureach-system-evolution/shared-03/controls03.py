"""Pre-integration, frozen pixel and address equivalence gates. No proof authority."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import access03 as a
from adaptive import seal
from closure import Grant, bind, digest, wire
from media02 import bind_analysis
from sources03 import MEDIA, PINS


def report(**row):
    print(wire(row).decode(), flush=True)


def check(case, m, hashes, frozen):
    n = len(m.clock)
    reader = a.Reader(m, (320, 180), frozen, hashes)
    targets = sorted({0, min(60, n-1), n//2, n//2+1, n//2+13, n-10, n-1})

    def fetch(ids):
        out = list(reader.read(m.path, (320, 180), len(ids), ordinals=ids))
        assert len(ids) == len(out) and all(sha256(b).digest() == hashes[i]
                                            for i, b in zip(ids, out, strict=True))
        return sha256(b''.join(sha256(b).digest() for b in out)).hexdigest()

    result = fetch(targets)
    report(case=case, kind='ordered', targets=targets, seal=result, events=m.events[-2:])
    if case in MEDIA:
        assert m.events[-1]['kind'] == 'bounded' and m.events[-1]['reject'] is None
    ids = list(range(61, 67))
    plan = a.windows(m, ids)
    start, _, rows, group = plan[0]
    wrong = [(start, m.clock[-1]['pts'], rows, group)]
    with patch.object(a, 'windows', return_value=wrong):
        got = fetch(ids)
    event, walk = m.events[-2:]
    assert event['reject'] and event['decoded'] <= event['cap']['frames'] and walk['kind'] == 'walk'
    report(kind='future_hint', case=case, events=[event, walk], seal=got)
    if case == '644':
        mid = list(range(n//2, n//2+14))
        s = fetch(mid)
        assert m.events[-1]['reject'] is None
        report(kind='middle', case=case, seal=s, events=[m.events[-1]])
    if case != 'CFR':
        return
    faults = {}
    for why in ('pixels', 'pts', 'deadline', 'order', 'budget'):
        if why == 'pixels':
            bad = hashes.copy()
            bad[ids[0]] = bytes(32)
            real = a.attempt
            def altered(m, size, ids, hashes, plan):
                return real(m, size, ids, bad, plan)
            context = patch.object(a, 'attempt', altered)
        elif why == 'pts':
            changed = [r.copy() for r in rows]
            changed[-1][0] += 1
            context = patch.object(a, 'windows', return_value=[(start, plan[0][1], changed, group)])
        elif why == 'deadline':
            real = a.attempt
            context = patch.object(a, 'attempt', lambda *args: real(*args, timeout=0.001))
        elif why == 'order':
            run = subprocess.run
            def malformed(*args, **kw):
                p = run(*args, **kw)
                head, data = p.stdout.split(b'\n', 1)
                doc = json.loads(head)
                doc['order'].reverse()
                p.stdout = wire(doc) + b'\n' + data
                return p
            context = patch.object(a, 'subprocess', SimpleNamespace(
                run=malformed, CalledProcessError=subprocess.CalledProcessError,
                TimeoutExpired=subprocess.TimeoutExpired))
        else:
            context = patch.object(a, 'WORK', 1)
        with context:
            assert fetch(ids) == got
        assert m.events[-1]['kind'] == 'walk'
        faults[why] = m.events[-2]['reject'] if why != 'budget' else m.events[-1]['reason']
    assert faults == dict(pixels='pixels', pts='pts_key_or_shape', deadline='deadline',
                          order='order_or_count', budget='limits'), faults
    for invalid in ([1, 1], [2, 1], [-1], [n], [True]):
        try:
            list(reader.read(m.path, (320, 180), len(invalid), ordinals=invalid))
        except ValueError:
            continue
        raise AssertionError('accepted invalid support')
    report(kind='faults', faults=faults, exact_walk=True, invalid_rejected=5)


def natural(case, src, work):
    # Test harness only. Production entry has no path to these private sidecars.
    bind()
    from evidenweft_runtime import indexing
    doc = json.loads((work / (case + '.clock')).read_bytes())
    data = (work / (case + '.hashes')).read_bytes()
    hashes = [data[i:i+32] for i in range(0, len(data), 32)]
    pin = next(r for r in map(json.loads, (work/'certify.jsonl').read_text().splitlines())
               if r['case'] == case)
    assert pin['source'] == seal(src) == PINS[MEDIA[case]] and sha256(data).hexdigest() == pin['bgr']
    m = SimpleNamespace(meta=doc['streams'][0], clock=doc['frames'], events=[],
                        path=src, guard=lambda: None, key=[])
    last = -1
    for i, f in enumerate(m.clock):
        if f['key_frame']:
            last = i
        m.key.append(last)
    assert digest(m.key) == pin['keys'] and len(m.clock) == len(hashes)
    check(case, m, hashes, indexing.raster_stream)


def fixture(case, path):
    options = {'CFR': ['-bf', '0'], 'VFR': ['-vf', "select='not(eq(mod(n,5),2))'"],
               'openB': ['-x264-params', 'open-gop=1:bframes=3'],
               'offset': ['-output_ts_offset', '3.25'], 'other': ['-c:v', 'mpeg4', '-bf', '2']}
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=25:d=6',
                    '-c:v', 'libx264', '-g', '24', '-colorspace', 'bt709', '-color_range', 'tv',
                    *options[case], '-fps_mode', 'passthrough', str(path)], check=True)
    g = Grant('fixture-' + case, seal(path), 1)
    with bind_analysis(path, g, lambda x: x == g, 'D') as (task, media):
        if case == 'VFR':
            assert len({j-i for i, j in zip(task.pts, task.pts[1:])}) > 1
        if case == 'offset':
            assert task.pts[0] > 0
        hashes = [sha256(b).digest() for b in task.index.raster_stream(path, (320, 180), len(task.pts))]
        check(case, media, hashes, task.index.raster_stream)


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        for name in sys.argv[3:]:
            if name in MEDIA:
                natural(name, Path(sys.argv[1]) / (MEDIA[name]+'.mp4'), Path(sys.argv[2]))
            else:
                fixture(name, Path(folder) / (name + '.mp4'))
