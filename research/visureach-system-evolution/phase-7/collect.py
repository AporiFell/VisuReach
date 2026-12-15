"""Fixed calls only. Keep the entire working directory private. No scoring or answer-key input."""
from collections import Counter
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from time import perf_counter
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'phase-6'))
from replay import CANDIDATE, Client, builds, canonical, close, digest, env, git, instrument, pin
from lab import BASE, EW, PL, RC5
from types import SimpleNamespace

ARMS = ['audit', 'candidate']
DOC = BASE / 'docs/research/visureach-system-evolution'
LOCK = '0aa6fa4cf3125afc9242a0d379adc0dd9a662dd25c1faf910fdcc39babd91c8f'


def sha(path):
    return digest(path.read_bytes())


def installed(root):
    dirs, receipts = builds(root, CANDIDATE)
    expected = json.loads((DOC/'phase-6/replay.json').read_text())['packages']
    for arm, path in dirs.items():
        files = [*path.glob('python/*.py'), *(path/'vendor/P2_24').rglob('*')]
        hashes = {p.relative_to(path).as_posix():sha(p) for p in files if p.is_file() and '__pycache__' not in p.parts}
        receipts[arm].update(matches_phase6=receipts[arm] == expected[arm],
                             runtime=digest(json.dumps(hashes, sort_keys=True).encode()))
    return dirs, receipts


def host():
    def line(*cmd):
        return subprocess.check_output(cmd, text=True).splitlines()[0]
    return dict(kernel=platform.release(), machine=platform.machine(), os=platform.freedesktop_os_release()['PRETTY_NAME'],
                cpu=next(s.split(':')[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
                         if s.startswith('model name')),
                quota=[Path('/sys/fs/cgroup', f).read_text().strip() for f in ('cpu.max','memory.max')],
                python=platform.python_version(), python_packages={p:version(p) for p in ('numpy','Pillow','opencv-python-headless')},
                node=line('node','-v'), npm=line('npm','-v'), ffmpeg=line('ffmpeg','-version'),
                ffprobe=line('ffprobe','-version'), ocr=line('tesseract','--version'))


def request(c, src, mode, arm, pts):
    c.call('video_open', path=str(src))
    if mode in ('rate','replace'):
        c.value('video_text_search', channel='subtitle')
        return
    if mode == 'H2':
        word, other = ('lune','Mond')[::1 if src.stem == 'H2a' else -1]
        def text(lo=4.25, hi=7.5, query='', cursor=0, channel='subtitle'):
            return c.value('video_text_search', channel=channel, query=query, start=lo, end=hi,
                           cursor=cursor, page_size=2)
        row = first = text(query=word)
        for _ in range(4):
            if row['next_cursor'] is None:
                break
            row = text(query=word, cursor=row['next_cursor'])
        text(query=word)
        text(query=other)
        text(4.25,4.5)
        text(4.3,4.4)
        if arm == 'rc5':
            text(query=other, channel='auto')
            text(4.3,4.4,channel='auto')
        c.value('evidence_reference', ids=[first['result_ref'], first['track_ref']])
        return

    def read(ticks):
        response = c.call('delivery_request', pts=ticks, reason='Inspect native marker region and boundaries')
        ids = re.findall(r'evidence_id=(\S+)', response[0]['text'])
        c.value('claim_verify', evidence_ids=ids)
        return ids

    def coverage():
        c.call('observation_coverage', zoom='frames')

    if mode == 'switch':
        coverage()
        c.value('observation_record', action='list')
    c.call('observation_goal', goal='Check the native marker and distinguish earlier visible states')
    if mode in ('direct','switch'):
        ids = read([3050])
        if mode == 'switch':
            rev = c.value('observation_record', action='create', kind='direct', claim_scope='visual',
                          content='A rectangle is visible in the frame.', evidence_ids=ids)
            c.value('claim_verify', revision_id=rev['revision_id'])
            c.call('video_open', path=str(src))
            coverage()
            c.value('observation_record', action='list')
            c.value('claim_verify', revision_id=rev['revision_id'])
    elif mode in ('stop','full'):
        c.value('video_text_search', channel='subtitle', query='saved', start=8, end=9.5)
        read([9000])
        if mode == 'full':
            read([p for p in pts if p != 9000])
    elif mode == 'H4plain':
        read([0,1000,1500])
        c.value('frame_ocr', pts=0, language='uninstalled_phase7')
        ocr = c.value('frame_ocr', pts=0, language='eng')
        flat = c.value('visual_compare', pts_a=1000, pts_b=1500)
        c.value('evidence_reference', ids=[ocr['result_ref'],flat['result_ref']])
    elif mode == 'H4':
        ids = read(pts)
        crops = []
        for scale in (2,3):
            desc, _ = c.call('evidence_crop', evidence_id=ids[0], native_xywh=[60,262,450,98],
                             scale=scale, reason='Inspect colored edges')
            crops.append(json.loads(desc['text'])['derived_id'])
        c.value('frame_ocr', pts=0, language='uninstalled_phase7')
        ocr = c.value('frame_ocr', pts=0, language='eng')
        pairs = [c.value('visual_compare', pts_a=a, pts_b=b)['result_ref']
                 for a,b in [(0,500),(500,0),(1000,1500)]]
        c.value('claim_verify', evidence_ids=ids[:1]+crops)
        c.value('evidence_reference', ids=ids[:1]+crops+[ocr['result_ref']]+pairs)
        coverage()
    elif mode == 'H5':
        for end in (28,28,58,64):
            cursor = 0
            while True:
                block, = c.call('catalog_search', dimension='D2', start=0, end=end, mode='earliest',
                                cursor=cursor, page_size=30)
                more = re.search(r'next_cursor=(\d+)', block['text'])
                if not more:
                    break
                assert cursor < int(more[1]) <= len(pts)
                cursor = int(more[1])
        coverage()
        read([pts[0], pts[-1]])
        coverage()
        for i in range(1, len(pts)-1, 8):
            read(pts[i:min(i+8,len(pts)-1)])
        coverage()
    else:
        raise ValueError('undefined case')


class Capture(Client):
    def call(self, name, **kw):
        start = perf_counter()
        blocks = super().call(name, **kw)
        end = perf_counter()
        self.trace.append(dict(name=name, args=kw, blocks=blocks,
                               elapsed=round(1000*(end-start),2), at=round(1000*(end-self.start),2)))
        return blocks


def snapshot(cache):
    def signature(p):
        return [p.stat().st_ino, p.stat().st_mtime_ns, sha(p)]
    return dict(native={str(p.relative_to(cache)):signature(p) for p in cache.glob('*/**/native/frame_*.png')},
                journals={p.name:sha(p) for p in (cache/'active-journal-v3').glob('*.jsonl')})


def capture(folder, label, arm, mode, src, pts, plugins, rc):
    if not folder.exists():
        folder.mkdir()
        instrument(folder)
        (folder/'scratch').mkdir()
        (folder/'cache').mkdir()
    cache = folder/'cache'
    cfg = folder/'config.json'
    opts = dict(compactEvidence=False, cacheDir=str(cache))
    for name in ('ffmpeg','python','tesseract'):
        opts[name+'Path'] = str(folder/'bin'/name)
    if mode == 'rate':
        opts['sampleFps'] = 2
    if arm == 'rc5':
        opts.update(evidenweftPath=str(rc.ew), prediloomPath=str(rc.pl))
    cfg.write_text(json.dumps(opts))
    log = folder/(label + '.count')
    runenv = dict(env(), TMPDIR=str(folder/'scratch'), VR6_COUNTS=str(log),
                  PATH=str(folder/'bin')+os.pathsep+os.environ['PATH'])
    adapter = mode in ('cancel','owner')
    argv = (['node', HERE/'host.mjs', mode, cfg, src, *(plugins[k] for k in arm.split('+'))]
            if adapter else ['node', plugins[arm]/'mcp_stdio.js', cfg, src.parent])
    out = dict(before=snapshot(cache))
    start = perf_counter()
    with (folder/(label+'.stderr')).open('wb') as err, subprocess.Popen(
            argv, cwd=folder, env=runenv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err) as proc:
        try:
            if adapter:
                from select import select
                assert select([proc.stdout], [], [], 120)[0]
                out['adapter'] = json.loads(proc.stdout.readline())
            else:
                c = Capture(proc)
                c.trace = out['trace'] = []
                c.start = start
                meta = c.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                             clientInfo=dict(name='phase7', version='1'))
                tools = c.rpc('tools/list')['tools']
                out.update(registry=[meta['serverInfo']['version'],len(tools),canonical(tools)],
                           channels=next(t for t in tools if t['name']=='video_text_search')['inputSchema']
                           ['properties']['channel']['enum'])
                if mode == 'negative':
                    failed = c.rpc('tools/call', name='video_open', arguments={'path':str(src)})
                    out['rejected'] = failed.get('isError') and 'Missing last-frame duration' in failed['content'][0]['text']
                else:
                    if mode in ('stop','full'):
                        out['tools'] = tools
                    request(c, src, mode, arm, pts)
            elapsed = round(1000*(perf_counter()-start),2)
        finally:
            usage = close(proc)
    counts = Counter(log.read_text().splitlines() if log.exists() else [])
    counts['node'] = 1
    out['after'] = snapshot(cache)
    out['new'] = [json.loads(line) for name in out['after']['journals']
                  if name not in out['before']['journals']
                  for line in (cache/'active-journal-v3'/name).read_text().splitlines() if line]
    out['clean'] = not list((folder/'scratch').iterdir())
    files = [p for p in cache.rglob('*') if p.is_file()]
    out['cost'] = dict(total_ms=elapsed, cpu_ms=round(1000*(usage.ru_utime+usage.ru_stime),2),
                       rss_kib=usage.ru_maxrss, launches=dict(counts),
                       cache_bytes=sum(p.stat().st_size for p in files))
    for key, name in [('image_ms','delivery_request'),('proof_ms','claim_verify')]:
        out['cost'][key] = next((r['at'] for r in out.get('trace',[]) if r['name']==name),None)
    return out


def main(work, suite, rc, dev):
    assert __debug__ and sys.platform == 'linux'
    work.mkdir(mode=0o700)
    lock = suite/'lock.json'
    if not dev:
        assert sha(lock) == LOCK
    inputs = json.loads(lock.read_text())['inputs']
    for name, row in inputs.items():
        assert sha(suite/'media'/(name+'.mkv')) == row['sha256']
    plugins, packages = installed(work)
    plugins['rc5'] = pin(rc)
    info = dict(host=host(), packages=packages, comparison=[RC5,EW,PL], lock=sha(lock), development=dev)
    (work/'run.json').write_text(json.dumps(info,indent=2))
    print('package match', [r['matches_phase6'] for r in packages.values()], flush=True)
    assert all(r['matches_phase6'] for r in packages.values())
    def run(label, arm, mode, name, shared=None, alias=False):
        print(label, flush=True)
        folder = work/(shared or label)
        src = suite/'media'/(name+'.mkv')
        if alias:
            path = work/('input-'+arm)/'clip.mkv'
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(src.read_bytes())
            src = path
        assert sha(src) == inputs[name]['sha256']
        meta = dict(label=label, arm=arm, mode=mode, name=name, folder=folder.name)
        try:
            meta.update(capture(folder,label,arm,mode,src,inputs[name]['pts'],plugins,rc))
        except Exception as exc:
            meta['failure'] = type(exc).__name__
            traceback.print_exc()
        with (work/'rows.jsonl').open('a') as f:
            f.write(json.dumps(meta)+'\n')

    for i in range(1,2 if dev else 5):
        for mode in ('direct','stop','full'):
            for arm in ARMS[::1 if i%2 else -1]:
                group = f'P-{i}-{mode}-{arm}'
                for kind in ('empty','restart'):
                    run(group+'-'+kind,arm,mode,'H1' if mode=='direct' else 'H3a',group)
    for arm in [*ARMS,'rc5']:
        for name in ('H2a','H2b'):
            run(name+'-'+arm,arm,'H2',name)
        if arm == 'rc5':
            continue
        run('negative-'+arm,arm,'negative','H1-no-duration')
        for name in ('H3a','H3b','H3c','H3d'):
            for mode in ('stop','full'):
                run(name+'-'+arm+'-'+mode,arm,mode,name)
        for mode in ('H4','H4plain','H5','cancel'):
            run(mode+'-'+arm,arm,mode,'H5' if mode=='cancel' else mode)
        for i,name in enumerate(('H2a','H2b','H2b','H2b')):
            run(f'change-{arm}-{i}',arm,'rate' if i==3 else 'replace',name,'change-'+arm,True)
    for j, arm in enumerate([*ARMS,'audit','candidate']):
        run(f'switch-{j}',arm,'switch','H1','switch' if j<3 else None)
    for j, arms in enumerate(('audit+candidate+audit','candidate')):
        run(f'owner-{j}',arms,'owner','H1')
    pin(rc)


if __name__ == '__main__':
    w,s,r,e,p = [Path(x).resolve() for x in sys.argv[1:6]]
    assert sys.argv[6:] in ([], ['--dev'])
    main(w,s,SimpleNamespace(rc5=r,ew=e,pl=p),bool(sys.argv[6:]))
