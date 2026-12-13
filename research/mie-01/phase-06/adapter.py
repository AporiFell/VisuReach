"""Fixture-only stdio research worker. No product imports or external inputs."""
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Barrier, Lock
from time import perf_counter_ns as now

from fixture import h, HERE


def pack(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode()


LOCK = json.loads((HERE/'lock.json').read_text())
SRC, STORE = map(Path, sys.argv[1:3])
ARM, CAP = sys.argv[3], int(sys.argv[4])
lru = OrderedDict()
mutex = Lock()
used = 0


def parse(data, version):
    if version == 1:
        blocks = data.decode().strip().split('\n\n')
    else:
        blocks = re.split(r'\r?\n\s*\r?\n', data.decode('utf-8-sig').strip())
    def ticks(t):
        hh, mm, ss, ms = map(int, re.split('[:,]',t))
        return ((hh*60+mm)*60+ss)*1000+ms
    rows = []
    for block in blocks:
        _, span, text = block.splitlines()
        a, b = span.split(' --> ')
        rows.append([ticks(a), ticks(b), text])
    return pack(rows)


def send(x):
    print(json.dumps(x,separators=(',',':')),flush=True)


def serve(q, pair=None):
    global used
    if pair:
        pair.wait()
    if not q.get('authorized') or q.get('cancelled') or q.get('label') not in LOCK['items']:
        return dict(status='denied' if not q.get('authorized') else
                    'cancelled' if q.get('cancelled') else 'unknown', ops=[])
    root = h(SRC.read_bytes())
    assert root == LOCK['source']
    item = LOCK['items'][q['label']]
    v, ctx = q['parser'], q['context']
    ops = []
    parents = {}

    def node(name, local, deps, compute):
        global used
        spec = [root,'mux1',q['session'],q['epoch'],name,local,
                [parents[d] for d in deps],LOCK['tools']['ffmpeg']['sha'],
                LOCK['tools']['ffprobe']['sha'],[v,ctx] if ARM=='coarse' else None]
        key = h(pack(spec))
        path = STORE/key
        before = now()
        # Single shared lock through miss computation is intentional for this service.
        with mutex:
            op = dict(node=name,key=key,wait_ns=now()-before,hit=key in lru,
                      read=0,written=0,evicted=0,sync_ns=0)
            if op['hit']:
                buf = path.read_bytes()
                length, expected = lru.pop(key)
                assert len(buf)==length and h(buf)==expected
                header, data = buf.split(b'\n',1)
                assert header == pack([key,h(data)])
                lru[key] = length, expected
                op['read'] = length
            else:
                data = compute()
                if ARM!='off':
                    buf = pack([key,h(data)])+b'\n'+data
                    if len(buf)<=CAP:
                        while used+len(buf)>CAP:
                            old, (size, _) = lru.popitem(last=False)
                            (STORE/old).unlink()
                            used -= size
                            op['evicted'] += size
                        start = now()
                        with path.open('xb') as f:
                            f.write(buf)
                            f.flush()
                            os.fsync(f.fileno())
                        op['sync_ns'] = now()-start
                        lru[key] = len(buf),h(buf)
                        used += len(buf)
                        op['written'] = len(buf)
                    else:
                        op['oversize'] = True
            op['resident'] = used
            assert 0 <= used <= CAP
            op['sha'] = h(data)
            parents[name] = h(pack([key, op['sha']]))
            ops.append(op)
            return data

    def run(*argv):
        return subprocess.check_output(argv,timeout=30,stderr=subprocess.DEVNULL)
    desc = json.loads(node('D', [0,3], [], lambda: run(
        'ffprobe','-v','error','-show_entries','stream=index,time_base,start_pts,codec_name:packet=stream_index,pts,duration',
        '-of','json',SRC)))
    assert desc['streams']==LOCK['streams']
    pts = [r['pts'] for r in desc['packets'] if r['stream_index']==0]
    assert pts==LOCK['frames']
    base = ['ffmpeg','-v','error','-copyts','-threads','1','-i',SRC]
    raw = node('S',[3,'srt'],['D'],lambda: run(*base,'-map','0:3','-f','srt','-'))
    cues = json.loads(node('U',[v,3,'1/1000'],['S'],lambda:parse(raw,v)))
    cue, = [x for x in cues if x[2]==item['cue'][2]]
    assert cue==item['cue'] and any(p['stream_index']==3 and p['pts']==cue[0] and
        p['duration']==cue[1]-cue[0] for p in desc['packets'])
    evidence = dict(source=root,subtitle_stream=3,time_base='1/1000',cue=cue)
    if not pair:
        send(evidence)
    idx = item['index']
    ticks = pts[idx-ctx:idx+1]
    def decode():
        result = run(*base,'-map','0:0','-vf',f"select=between(pts\\,{ticks[0]}\\,{ticks[-1]})",
                     '-fps_mode','passthrough','-pix_fmt','rgb24','-threads','1','-f','rawvideo','-')
        assert len(result)==len(ticks)*46080
        return result[-46080:]
    frame = node('K',[0,'1/1000',ticks,'rgb24'],['D'],decode)
    assert h(frame)==item['rgb'] and h(SRC.read_bytes())==root
    return dict(status='issued',evidence=evidence,stream=0,pts=ticks[-1],ticks=ticks,
                source_reads=2*SRC.stat().st_size,subscriber=q['id'],scope=[q['session'],q['epoch']],
                frame=base64.b64encode(frame).decode(),parents=parents,ops=ops)


if not __debug__:
    raise RuntimeError('Assertions required')
for line in sys.stdin:
    req = json.loads(line)
    if isinstance(req,list):
        barrier = Barrier(2)
        with ThreadPoolExecutor(2) as pool:
            send(list(pool.map(lambda q:serve(q,barrier),req)))
    else:
        send(serve(req))
