"""Only one synthetic direct request. Each invocation creates a fresh private stage."""
import base64
from collections import Counter
import io
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from time import perf_counter
import traceback

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'phase-7'))
import collect as old
import freeze
from packages import install
from replay import canonical, close, env, instrument
from stats8 import pilot

SEED = 826041
REGISTRY = ['0.6.0', 32, '580fd5d45ee316ad6386727928e33b7d3cfc270cd490188335b259eb0ddd8fc0']


def fixture(root):
    (root/'media').mkdir()
    (root/'key').mkdir()
    rng = random.Random(SEED)
    ink = tuple(rng.randrange(30,110) for _ in range(3))
    frames = []
    for i in range(5,17):
        im = Image.new('RGB', (384,216), '#f8f6f1')
        pen = ImageDraw.Draw(im)
        pen.rectangle((24,32,59,67), '#cc2244')
        pen.rectangle((10*i,174,10*i+28,191), ink)
        pen.line((84,50,344,50), ink, 7)
        frames.append(im)
    pts = [3000,3050,3200,3250,3300,3500,3550,3600,3700,3750,3800,3850]
    lock = freeze.make(root, 'H1', frames, pts, '20')
    lock.update(seed=SEED, rgb=freeze.sha(frames[1].tobytes()))
    assert lock['sha256'] != '03e7eb39ded5da38b58d374ec33868969a9c22de5885f4cbb71534cea83908a2'
    freeze.save(root/'input.json', lock)


def sensors():
    out = {'load':os.getloadavg()}
    for key, path in [('cpu','cpu.stat'),('memory','memory.events'),('bytes','memory.current'),
                      ('cpu_psi','cpu.pressure'),('mem_psi','memory.pressure')]:
        p = Path('/sys/fs/cgroup')/path
        out[key] = p.read_text().strip() if p.exists() else None
    return out


def verify(folder, row, lock, source):
    assert old.sha(source) == lock['sha256']
    assert row['registry'] == REGISTRY and row['tools'] == 4 and row['exit'] == 0
    assert not any((folder/'scratch').iterdir())
    restart = row['tier']=='restart'
    if row['kind']!='bare':
        assert row['launches']==({'node':1,'ffprobe':1,'ffmpeg':1} if restart else
                                  {'node':1,'python':1,'ffprobe':3,'ffmpeg':3})
    cache = folder/'cache'
    journal, = row['after']['journals'].keys()-row['before']['journals'].keys()
    events = [json.loads(line) for line in (cache/'active-journal-v3'/journal).read_text().splitlines() if line.strip()]
    opening, goal, delivery = events[:3]
    assert opening['reused_index'] == restart and opening['sampling']['fps'] == 5
    assert opening['sampling']['downgrade'] is None and opening['catalog_frames']==6
    assert all(e['video_sha256']==lock['sha256'] for e in events[:3])
    assert goal['task_id']==delivery['task_id']
    frame, = delivery['frames']
    assert delivery['requested']==delivery['images_delivered']==1
    assert opening['event']=='video_open' and goal['event']=='goal' and delivery['event']=='delivery_request'
    assert [q['name'] for q in row['trace']]==['video_open','observation_goal','delivery_request','claim_verify']
    assert row['trace'][2]['args']['pts']==[3050]
    assert not frame['in_catalog'] and frame['presentation']=='native_rgb_png'
    result = json.loads(row['trace'][3]['blocks'][0]['text'])
    assert result['video_sha256']==lock['sha256'] and result['source_integrity']=='verified'
    assert result['semantic_support']=='requires_independent_review'
    item, = result['items']
    assert item['integrity']=='verified' and item['evidence_id']==frame['evidence_id']
    assert row['trace'][3]['args']['evidence_ids']==[item['evidence_id']]
    assert item['frame']==dict(pts=3050, seconds=3.05, source_frame=1, time_base='1/1000')
    assert all(frame[k]==v for k,v in item['frame'].items())
    native, = row['after']['native']
    png = (cache/native).read_bytes()
    header, attachment = row['trace'][2]['blocks']
    assert frame['evidence_id'] in header['text'] and 'pts=3050 source_frame=1' in header['text']
    assert attachment['mimeType']=='image/png'
    assert row['after']['native'][native][2]==freeze.sha(png)
    data = base64.b64decode(attachment['data'], validate=True)
    assert freeze.sha(data)==frame['attachment_sha256']
    assert freeze.sha(png)==frame['png_sha256']==item['original_sha256']==item['redecoded_sha256']
    if restart:
        assert row['before']['native']==row['after']['native']
    for payload in (data,png):
        image = Image.open(io.BytesIO(payload))
        assert image.size==(384,216) and freeze.sha(image.convert('RGB').tobytes())==lock['rgb']
    row.update(source=lock['sha256'], png=freeze.sha(png), attachment=freeze.sha(data), rgb=lock['rgb'])


def run(folder, plugin, source, lock, row):
    kind, tier = row['kind'], row['tier']
    cache = folder/'cache'
    if tier=='empty':
        folder.mkdir()
        cache.mkdir()
        (folder/'scratch').mkdir()
        if kind!='bare':
            instrument(folder)
    cfg = folder/'config.json'
    opts = dict(compactEvidence=False, cacheDir=str(cache))
    config = dict(env(), TMPDIR=str(folder/'scratch'))
    args = ['node', plugin/'mcp_stdio.js', cfg, source.parent]
    count = folder/(tier+'.count')
    for name in ['python','ffmpeg','tesseract']:
        target = sys.executable if name=='python' else shutil.which(name)
        opts[name+'Path'] = target if kind=='bare' else str(folder/'bin'/name)
    if kind!='bare':
        config.update(VR6_COUNTS=str(count), PATH=str(folder/'bin')+os.pathsep+os.environ['PATH'])
    if kind=='deep':
        config.update(VR8_LOG=str(folder/(tier+'.probe')), PYTHONPATH=str(HERE/'probe'))
        args[1:1] = ['--import', str(HERE/'probe.mjs')]
    cfg.write_text(json.dumps(opts))
    row.update(before=old.snapshot(cache), pre=sensors(), trace=[])
    start = perf_counter()
    with (folder/(tier+'.stderr')).open('wb') as err, subprocess.Popen(
        args, cwd=folder, env=config, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err) as proc:
        try:
            launched = perf_counter()
            client = old.Capture(proc)
            client.trace, client.start = row['trace'], start
            meta = client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                              clientInfo=dict(name='phase7', version='1'))
            initialized = perf_counter()
            tools = client.rpc('tools/list')['tools']
            discovered = perf_counter()
            row.update(registry=[meta['serverInfo']['version'],len(tools),canonical(tools)],
                       channels=next(t for t in tools if t['name']=='video_text_search')['inputSchema']
                       ['properties']['channel']['enum'])
            old.request(client,source,'direct','audit',lock['pts'])
            end = perf_counter()
            row.update(t0=start, total_ms=round(1000*(end-start),2), spawn=1000*(launched-start),
                       initialize=1000*(initialized-launched), discover=1000*(discovered-initialized))
            sched = Path('/proc', str(proc.pid), 'schedstat')
            row['sched'] = list(map(int,sched.read_text().split())) if sched.exists() else None
        finally:
            usage = close(proc)
            row.update(exit=proc.returncode, cpu_ms=round(1000*(usage.ru_utime+usage.ru_stime),2),
                       rss_kib=usage.ru_maxrss, voluntary=usage.ru_nvcsw, involuntary=usage.ru_nivcsw,
                       post=sensors())
    row.update(after=old.snapshot(cache), tools=len(row['trace']), cache_bytes=sum(
        p.stat().st_size for p in cache.rglob('*') if p.is_file()),
        launches=dict(Counter(['node',*count.read_text().splitlines()])) if kind!='bare' else None)
    row.update(image_ms=row['trace'][2]['at'], proof_ms=row['trace'][3]['at'])
    verify(folder,row,lock,source)


def main(root, phase):
    if not __debug__ or sys.platform!='linux' or phase not in ('aa','profile','ac'):
        raise RuntimeError('Use Linux without -O and specify aa, profile or ac')
    if phase=='aa':
        root.mkdir(mode=0o700)
        fixture(root)
        order = ['12','21','21','12']*2
    else:
        n = pilot(root/'aa')
        if phase=='ac':
            assert n, 'A/A gate closed'
            order = ['1C','C1']*(n//2)
        else:
            order = [''.join(p) for p in itertools.permutations('bwd')]
    target = root/phase
    target.mkdir()
    source = root/'media/H1.mkv'
    lock = json.loads((root/'input.json').read_text())
    assert old.sha(source)==lock['sha256']
    pins = json.loads((old.DOC/'phase-6/replay.json').read_text())['packages']
    plugins, packages = {}, {}
    for a in ('12' if phase=='aa' else '1C' if phase=='ac' else '1'):
        pin = pins['candidate' if a=='C' else 'audit']
        plugins[a], packages[a] = install(target/('p'+a),pin['commit'])
        assert packages[a]==pin
    host = old.host()
    if phase!='aa':
        prior = json.loads((root/'aa/run.json').read_text())
        assert prior['host']==host and prior['lock']==lock
    freeze.save(target/'run.json', dict(host=host, packages=packages, order=order, lock=lock))
    errors = 0
    with (target/'rows.jsonl').open('x') as log:
        for i,seq in enumerate(order,1):
            for j,code in enumerate(seq):
                kind = dict(b='bare', w='wrap', d='deep').get(code,'wrap')
                folder = target/f'{i:02d}-{code}'
                for tier in ['empty','restart']:
                    row = dict(pair=i, position=j, code=code, kind=kind, tier=tier)
                    try:
                        run(folder, plugins.get(code,plugins['1']), source, lock, row)
                    except Exception:
                        row['failure'] = traceback.format_exc()
                        errors += 1
                        print(row['failure'],flush=True)
                    print(json.dumps(row),file=log,flush=True)
            print(phase,i,seq,'errors',errors,flush=True)
    assert old.host()==host and not errors
    if phase=='aa':
        pilot(target)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(),sys.argv[2])
