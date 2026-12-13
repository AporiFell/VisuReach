"""Linux synthetic PCM study. No external inputs, weights or product imports."""
import hashlib
import json
from pathlib import Path
import platform
import re
import resource
import subprocess
import sys
import tempfile
import time
from fractions import Fraction as Q

RATE, OUT, BLOCK, HALO = 48000, 16000, 8000, 256
RATIO = RATE // OUT
START = (270000, 252000)
GAP = 48000
LENGTH = 12 * RATE
CLOCK = time.perf_counter_ns
FF = ['ffmpeg', '-nostdin', '-hide_banner', '-nostats', '-filter_threads', '1', '-threads', '1']
CONFIG = ('0.5*c0+0.5*c1', 'c0')
RESAMPLE = 'aresample=16000:filter_size=32:phase_shift=10:exact_rational=1:dither_method=none:osf=s16'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode()


def run(args, data=None):
    proc = subprocess.run(args, input=data, capture_output=True, timeout=20)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors='replace')[-1500:])
    return proc.stdout, proc.stderr.decode(errors='replace')


def make(folder):
    # SHAKE output is a deterministic broadband signal. Never play it.
    sources = [hashlib.shake_256(f'mie-pcm-v1/{i}'.encode()).digest(4*LENGTH) for i in (0, 1)]
    args = FF + ['-v', 'error', '-fflags', '+bitexact']
    for i, data in enumerate(sources):
        raw = folder / f'{i}.s16'
        raw.write_bytes(data)
        args += ['-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', str(raw)]
    path = folder / 'clock.nut'
    for i, start in enumerate(START):
        graph = f'asetnsamples=n=480:p=0,asetpts=PTS+{start}+gte(N\\,{6*RATE})*{GAP}'
        args += ['-map', f'{i}:a:0', f'-filter:a:{i}', graph]
    run(args + ['-c:a', 'pcm_s16le', '-flags:a', '+bitexact', '-fflags', '+bitexact', '-f', 'nut', str(path)])
    return path, sources


def probe(path):
    raw, _ = run(['ffprobe', '-v', 'error', '-show_streams', '-show_frames',
                  '-show_entries', 'stream=index,time_base,sample_rate,channels:frame=stream_index,pts,nb_samples',
                  '-of', 'json', str(path)])
    obj = json.loads(raw)
    assert [s['index'] for s in obj['streams']] == [0, 1]
    spans = {}
    for s in obj['streams']:
        i = s['index']
        assert Q(s['time_base']) == Q(1, RATE) and int(s['sample_rate']) == RATE and s['channels'] == 2
        runs = []
        for f in obj['frames']:
            if f['stream_index'] != i:
                continue
            p, n = int(f['pts']), int(f['nb_samples'])
            if not runs or runs[-1][1] != p:
                runs.append([p, p])
            runs[-1][1] += n
        a = START[i]
        assert runs == [[a, a+LENGTH//2], [a+LENGTH//2+GAP, a+LENGTH+GAP]], runs
        spans[i] = runs
    return spans, sha(canonical(obj))


def filt(config):
    return 'pan=mono|c0=' + CONFIG[config] + ',' + RESAMPLE


def oracle(data, config):
    # Each complete contiguous epoch is processed just once, without any window seeks.
    return run(FF + ['-v', 'error', '-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', 'pipe:0',
                     '-af', filt(config), '-f', 's16le', 'pipe:1'], data)[0]


def decode(path, track, config, origin, lo, hi, halo):
    a = max(0, lo-halo)
    b = min(LENGTH//2//RATIO, hi+halo)
    p, q = origin+a*RATIO, origin+b*RATIO
    # Seek slightly earlier. Count the decoded frames visible to the graph separately.
    seek = max(0, (p-min(START))//RATE-1)
    graph = (f'ashowinfo,atrim=start_pts={p}:end_pts={q},ashowinfo,'
             'asetpts=PTS-STARTPTS,' + filt(config))
    out, log = run(FF+['-copyts']+(['-ss', str(seek)] if seek else [])+['-i', str(path),
                       '-map', f'0:{track}', '-af', graph, '-f', 's16le', 'pipe:1'])
    seen = [(int(k), int(x), int(n)) for k, x, n in re.findall(
        r'Parsed_ashowinfo_(\d+).*?pts:(-?\d+).*?nb_samples:(\d+)', log)]
    trimmed = [(x, n) for k, x, n in seen if k == 2]
    assert trimmed and trimmed[0][0] == p and sum(n for x, n in trimmed) == q-p, (p, q, trimmed[:1], trimmed[-1:])
    assert all(x+n == y for (x, n), (y, _) in zip(trimmed, trimmed[1:]))
    assert len(out) == (b-a)*2
    core = out[(lo-a)*2:(hi-a)*2]
    return core, dict(track=track, config=config, core_pts=[origin+lo*RATIO, origin+hi*RATIO],
                      feed_pts=[p, q], graph_in=sum(n for k, x, n in seen if k == 0),
                      filter_in=q-p, out=b-a, sha256=sha(core))


# Absolute output lattice [start, end). The two non-grid edges exercise ceil.
CASES = [
    ('first', 0, 0, 96217, 139003),
    ('repeat', 0, 0, 96217, 139003),
    ('expand', 0, 0, 91223, 154011),
    ('overlap', 0, 0, 147915, 181001),
    ('disjoint', 0, 0, 226013, 258007),
    ('track', 1, 0, 96217, 139003),
    ('mix', 0, 1, 96217, 139003),
    ('head_pad', 0, 0, 84990, 96500),
    ('gap', 0, 0, 178000, 210400),
    ('tail_pad', 0, 0, 278001, 310040),
]


def chunks(first, last, have):
    start = None
    for k in range(first, last+1):
        if k < last and k not in have:
            if start is None:
                start = k
        elif start is not None:
            yield start, k
            start = None


def usage():
    vals = [resource.getrusage(k) for k in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    return sum(v.ru_utime+v.ru_stime for v in vals), [v.ru_maxrss for v in vals]


def measure(path, cached):
    before = CLOCK()
    spans, clock_id = probe(path)
    probe_ns = CLOCK()-before
    before = CLOCK()
    src = sha(path.read_bytes())
    hash_ns = CLOCK()-before
    build = run(['ffmpeg', '-version'])[0].decode().splitlines()[0]
    cache = {}
    rows = []
    for phase in ['empty_start', 'replay']:
        for name, track, config, l, h in CASES:
            cpu0 = usage()[0]
            begin = CLOCK()
            # Source seconds start 1/3 tick before the selected lattice points.
            left, right = Q(l*3-1, RATE), Q(h*3-1, RATE)
            lo, hi = -(-left*OUT//1), -(-right*OUT//1)
            assert (lo, hi) == (l, h)
            result = bytearray(2*(hi-lo))
            pieces, calls = [], []
            hit = miss = 0
            for epoch, (origin, end) in enumerate(spans[track]):
                assert origin % RATIO == end % RATIO == 0
                x = max(lo, origin//RATIO)
                y = min(hi, end//RATIO)
                if x >= y:
                    continue
                a, b = x-origin//RATIO, y-origin//RATIO
                key = sha(canonical([src, track, clock_id, '1/48000', origin, end, epoch,
                                     build, filt(config), 'pcm-v1', BLOCK, HALO, OUT]))
                if cached:
                    bank = cache.setdefault(key, {})
                    first, last = a//BLOCK, (b+BLOCK-1)//BLOCK
                    hit += sum(k in bank for k in range(first, last))
                    for u, v in chunks(first, last, bank):
                        assert all(k not in bank for k in range(u, v))
                        data, call = decode(path, track, config, origin, u*BLOCK, v*BLOCK, HALO)
                        calls.append(call)
                        miss += v-u
                        for k in range(u, v):
                            bank[k] = data[(k-u)*BLOCK*2:(k-u+1)*BLOCK*2]
                    data = b''.join(bank[k] for k in range(first, last))
                    data = data[2*(a-first*BLOCK):2*(b-first*BLOCK)]
                else:
                    data, call = decode(path, track, config, origin, a, b, HALO)
                    calls.append(call)
                assert len(data) == (y-x)*2
                result[2*(x-lo):2*(y-lo)] = data
                pieces.append(dict(key=key, epoch=epoch, pts=[x*RATIO, y*RATIO],
                                   local=[x-lo, y-lo], sha256=sha(data)))
            digest = sha(result)
            rec = dict(phase=phase, name=name, stream=track, config=config, request=[str(left), str(right)],
                       output=[lo, hi], valid=pieces, padding=hi-lo-sum(v['local'][1]-v['local'][0] for v in pieces),
                       hit=hit, miss=miss, calls=calls, sha256=digest,
                       cache_bytes=sum(len(d) for bnk in cache.values() for d in bnk.values()))
            encoded = canonical(rec)
            rec['receipt'] = sha(encoded)
            rec['wall_ns'] = CLOCK()-begin
            cpu1, peaks = usage()
            rec['cpu_us'] = round((cpu1-cpu0)*1e6)
            rows.append(rec)
            # Compare outside measured scope in the parent via a temporary file.
            (path.parent / f"out-{len(rows)}").write_bytes(result)
    return dict(source=src, clock=clock_id, probe_ns=probe_ns, hash_ns=hash_ns, build=build,
                peak_kib_self_and_max_child=peaks, arm='C' if cached else 'I', rows=rows)


def difference(a, b):
    assert len(a) == len(b)
    errors = [n for n in range(len(a)//2) if a[2*n:2*n+2] != b[2*n:2*n+2]]
    return dict(samples=len(errors), first=errors[0] if errors else None, last=errors[-1] if errors else None)


def references(path, sources, spans):
    truth = {}
    negatives = []
    for i, src in enumerate(sources):
        raw = run(FF+['-v', 'error', '-i', str(path), '-map', f'0:{i}', '-f', 's16le', 'pipe:1'])[0]
        assert raw == src
        for cfg in (0, 1):
            full = bytearray(20*OUT*2)
            for j, (a, b) in enumerate(spans[i]):
                ref = oracle(src[j*LENGTH*2:(j+1)*LENGTH*2], cfg)
                assert len(ref) == (b-a)//RATIO*2
                full[2*(a//RATIO):2*(b//RATIO)] = ref
                cut, _ = decode(path, i, cfg, a, 5109, 36171, 0)
                negatives.append(dict(track=i, config=cfg, epoch=j,
                                      **difference(cut, ref[2*5109:2*36171])))
            truth[i, cfg] = full
    return truth, negatives


def study():
    with tempfile.TemporaryDirectory() as folder:
        path, src = make(Path(folder))
        spans, clock_id = probe(path)
        truth, negatives = references(path, src, spans)
        result = dict(platform=platform.system()+' '+platform.machine(), python=platform.python_version(),
                      ffprobe=run(['ffprobe', '-version'])[0].decode().splitlines()[0],
                      script_sha256=sha(Path(__file__).read_bytes()), source=sha(path.read_bytes()),
                      raw_sha256=[sha(d) for d in src], epochs=spans, clock=clock_id,
                      time_base='1/48000', output_rate=OUT, block=BLOCK, halo=HALO,
                      oracle={f'{i}-{c}':sha(x) for (i,c),x in truth.items()},
                      no_halo_controls=negatives, runs=[], start_exit_ns={}, errors=[])
        for name, args in [('ffmpeg', ['ffmpeg', '-version']), ('python', [sys.executable, '-B', '-c', 'pass'])]:
            costs = []
            for _ in range(15):
                start = CLOCK()
                run(args)
                costs.append(CLOCK()-start)
            result['start_exit_ns'][name] = costs
        for pair in range(5):
            for arm in ('IC' if pair%2 == 0 else 'CI'):
                rec = json.loads(run([sys.executable, '-B', __file__, 'arm', str(path), arm])[0])
                assert rec['clock'] == clock_id and rec['source'] == result['source']
                rec['pair'] = pair
                for idx, row in enumerate(rec['rows'], 1):
                    x, y = row['output']
                    expected = truth[row['stream'], row['config']][2*x:2*y]
                    actual = (path.parent / f'out-{idx}').read_bytes()
                    assert sha(actual) == row['sha256']
                    row['reference_sha256'] = sha(expected)
                    if actual != expected:
                        result['errors'].append(dict(arm=arm, pair=pair, index=idx, **difference(actual, expected)))
                    for part in row['valid']:
                        l, h = part['local']
                        assert part['pts'] == [(x+l)*RATIO, (x+h)*RATIO]
                        assert sha(actual[2*l:2*h]) == part['sha256']
                    if arm == 'C' and row['phase'] == 'replay':
                        assert not row['calls']
                result['runs'].append(rec)
        print(json.dumps(result, sort_keys=True, separators=(',', ':')))
        if result['errors']:
            raise SystemExit('Failed PCM comparisons, see errors in JSON')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if len(sys.argv) == 1:
        study()
    elif sys.argv[1] == 'arm':
        print(json.dumps(measure(Path(sys.argv[2]), sys.argv[3] == 'C')))
    else:
        raise SystemExit('Run python3 -B pcm.py')
