"""Timed localhost-free stdio study. Supply a fresh workspace per invocation."""
import base64
import io
import json
import os
from pathlib import Path
import re
import resource
import select
import subprocess
import sys
import tempfile
import threading
from time import perf_counter_ns as now

import psutil
from PIL import Image
from fixture import build, HERE, h

LOCK = json.loads((HERE/'lock.json').read_text())
PLAN = [('cold','A'),('hot','A'),('other','B'),('return','A'),('parser','A'),('context','A')]
NAMES = ['off','coarse-room','fine-room','coarse-small','fine-small']


def put(p, req):
    b = (json.dumps(req)+'\n').encode()
    p.stdin.write(b)
    p.stdin.flush()


def get(p):
    assert select.select([p.stdout],[],[],60)[0], 'timeout'
    line = p.stdout.readline()
    assert line, 'service exited'
    return json.loads(line)


def usage():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return [round((r.ru_utime+r.ru_stime)*1e6),r.ru_inblock,r.ru_oublock]


class Meter:
    def __init__(self,p):
        self.root = psutil.Process(p.pid)
        self.done = threading.Event()
        self.seen = {}
        self.rss = self.samples = 0
        self.thread = threading.Thread(target=self.watch,daemon=True)
        self.thread.start()

    def watch(self):
        while not self.done.is_set():
            try:
                rss = self.root.memory_info().rss
                for c in self.root.children(recursive=True):
                    try:
                        rss += c.memory_info().rss
                        self.seen[c.pid] = c.name()
                    except psutil.Error:
                        pass
                self.rss = max(self.rss,rss)
                self.samples += 1
            except psutil.Error:
                return
            self.done.wait(.005)

    def stats(self):
        self.done.set()
        self.thread.join()
        counts = {}
        for exe in self.seen.values():
            counts[exe]=counts.get(exe,0)+1
        r = self.root.io_counters()
        return dict(sampled_children=counts,rss_peak_B=self.rss,samples=self.samples,
                    proc_io={k:getattr(r,k) for k in ('read_chars','write_chars','read_bytes','write_bytes')})


class Product:
    seq = 0

    def __init__(self,p):
        self.p = p

    def rpc(self,method,**params):
        self.seq += 1
        put(self.p,dict(jsonrpc='2.0',id=self.seq,method=method,params=params))
        reply = get(self.p)
        assert reply['id']==self.seq
        return reply['result']

    def call(self,name,**args):
        r = self.rpc('tools/call',name=name,arguments=args)
        if r.get('isError'):
            raise RuntimeError(name)
        return r['content']

    def setup(self,source):
        info = self.rpc('initialize',capabilities={},protocolVersion='2025-11-25',
                        clientInfo=dict(name='mie06',version='1'))['serverInfo']
        assert info['version']==LOCK['archive']['version']
        tools = {t['name']:t['inputSchema'] for t in self.rpc('tools/list')['tools']}
        need = ['video_open','observation_goal','video_text_search','delivery_request','evidence_reference']
        assert set(need)<=tools.keys() and 'subtitle' in tools['video_text_search']['properties']['channel']['enum']
        self.call('video_open',path=str(source))
        self.call('observation_goal',goal='Verify ALPHA and BRAVO against original frame pixels at source PTS.')
        return dict(server=info,tools=len(tools),used=need,
                    schema_sha=h(json.dumps(tools,sort_keys=True).encode()))

    def request(self,item):
        a,b,word = item['cue']
        s = json.loads(self.call('video_text_search',channel='subtitle',query=word,
                                 start=a/1000,end=b/1000)[0]['text'])
        assert s['source_sha256']==LOCK['source'] and s['status']=='completed'
        assert s['channel']=='subtitle' and s['stream']['index']==3 and s['stream']['time_base']=='1/1000'
        assert s['items']==[dict(start_seconds=a/1000,end_seconds=b/1000,text=word)]
        first = now()
        text,image = self.call('delivery_request',pts=[item['pts']],reason='Check the original for '+word)
        assert f"pts={item['pts']} time_base=1/1000 source_frame={item['index']} " in text['text']
        png = base64.b64decode(image['data'],validate=True)
        im = Image.open(io.BytesIO(png))
        assert im.size==(160,96) and h(im.convert('RGB').tobytes())==item['rgb']
        ids=[s['track_ref'],s['result_ref'],re.search(r'evidence_id=(\S+)',text['text'])[1]]
        refs=json.loads(self.call('evidence_reference',ids=ids)[0]['text'])['items']
        assert [r['id'] for r in refs]==ids
        assert [r['type'] for r in refs]==['track_metadata','subtitle','original']
        assert [r['integrity'] for r in refs]==['stored_result_hash_verified']*2+['source_receipt']
        assert refs[-1]['pts']==item['pts'] and refs[-1]['time_base']=='1/1000'
        assert refs[-1]['source_frame']==item['index'] and refs[-1]['seconds']==item['pts']/1000
        return first,dict(png=h(png),png_B=len(png),source=s['source_sha256'],
            cue=item['cue'],pts=refs[-1]['pts'],rgb=item['rgb'],time_base=refs[-1]['time_base'],
            stream_pair=[0,s['stream']['index']],reference_types=[r['type'] for r in refs],
            reference_digests=[h(x.encode()) for x in ids],offset=s['source_time_offset'])


def evidence(item):
    return dict(source=LOCK['source'],subtitle_stream=3,time_base='1/1000',cue=item['cue'])


def check(reply,q):
    item = LOCK['items'][q['label']]
    assert reply['status']=='issued' and reply['subscriber']==q['id']
    assert reply['scope']==[q['session'],q['epoch']] and reply['evidence']==evidence(item)
    assert reply['stream']==0 and reply['pts']==item['pts']
    data=base64.b64decode(reply.pop('frame'),validate=True)
    assert len(data)==46080 and h(data)==item['rgb']
    reply['rgb']=h(data)
    assert [op['node'] for op in reply['ops']]==list('DSUK')
    for op in reply['ops']:
        assert reply['parents'][op['node']]==h(json.dumps([op['key'],op['sha']],separators=(',',':')).encode())
    assert reply['ops'][-1]['sha']==reply['rgb']
    return reply


def measure(root,python,host,n,arm,result):
    source = root/'media/clock.mkv'
    cache = host/'cache'
    cache.mkdir()
    base = arm.split('-')[0]
    cap = 32768 if 'small' in arm else 65536 if 'mid' in arm else 2097152 if 'room' in arm else 0
    if arm=='npm':
        cfg = host/'config.json'
        cfg.write_text(json.dumps(dict(pythonPath=str(python),ffmpegPath='/usr/bin/ffmpeg',
                       evidenweftPath=str(root/'ew'),cacheDir=str(cache),compactEvidence=False,allowDownloads=False)))
        argv=['node',root/'package/mcp_stdio.js',cfg,root/'media']
    else:
        argv=[sys.executable,'-B',HERE/'adapter.py',source,cache,base,str(cap)]
    env = dict(PATH=os.environ['PATH'],HOME=str(host),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1')
    rows=[]
    result.update(block=n,arm=arm,cap_B=cap,rows=rows)
    before=usage()
    start=now()
    p=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                       cwd=host,env=env,bufsize=0)
    meter=Meter(p)
    try:
        if arm=='npm':
            client=Product(p)
            result['capability']=client.setup(source)
        for i,(event,label) in enumerate(PLAN[:4] if arm=='npm' else PLAN):
            t = now() if i else start
            item=LOCK['items'][label]
            if arm=='npm':
                first,receipt=client.request(item)
            else:
                q=dict(id=i,label=label,parser=1+(i>=4),context=int(i>=5),session=f's{n}',epoch=1,authorized=True)
                put(p,q)
                assert get(p)==evidence(item)
                first=now()
                receipt=check(get(p),q)
            end=now()
            rows.append(dict(event=event,label=label,first_ns=first-t,complete_ns=end-t,receipt=receipt))
        result['sequence_ns']=end-start
        if arm!='npm':
            requests=[dict(q,id=i) for i in (6,7)]
            t=now()
            put(p,requests)
            replies=get(p)
            assert len(replies)==2
            checked=[check(r,s) for r,s in zip(replies,requests)]
            result['pair']=dict(complete_ns=now()-t,receipts=checked)
        result.update(meter.stats())
        files=[path.stat() for path in cache.rglob('*') if path.is_file()]
        result.update(files=len(files),disk_B=sum(f.st_size for f in files),
                      allocated_B=sum(f.st_blocks*512 for f in files))
    finally:
        meter.done.set()
        p.stdin.close()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        result['exit']=p.returncode
        result['cpu_us'],result['inblock'],result['oublock']=[a-b for a,b in zip(usage(),before)]
    assert p.returncode==0


def controls(root):
    with tempfile.TemporaryDirectory() as tmp:
        tests=[dict(label='A',authorized=False),dict(label='A',authorized=True,cancelled=True),
               dict(label='unknown',authorized=True)]
        for name in ['off','coarse','fine']:
            out=subprocess.check_output([sys.executable,'-B',HERE/'adapter.py',root/'media/clock.mkv',tmp,name,'32768'],
                input=b''.join((json.dumps(t)+'\n').encode() for t in tests))
            assert [json.loads(r) for r in out.splitlines()]==[
                dict(status=s,ops=[]) for s in ['denied','cancelled','unknown']]
        assert not list(Path(tmp).iterdir())


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    extra = sys.argv[1:2]==['--mid']
    archive,ew,python=map(lambda s:Path(s).absolute(),sys.argv[2 if extra else 1:])
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'inputs'
        assert build(root,archive,ew)==LOCK
        controls(root)
        for n in range(5):
            order=NAMES[n:]+NAMES[:n]
            order.insert(n,'npm')
            if extra:
                names=['off','coarse-mid','fine-mid']
                order=names[n%3:]+names[:n%3]
            for arm in order:
                result={}
                with tempfile.TemporaryDirectory() as work:
                    try:
                        measure(root,python,Path(work),n,arm,result)
                        result['status']='ok'
                    except Exception as exc:
                        import traceback
                        result['status']='failed'
                        result['error']=type(exc).__name__
                        result['line']=traceback.extract_tb(exc.__traceback__)[-1].lineno
                        if type(exc) is RuntimeError:
                            result['tool']=str(exc)
                    print(json.dumps(result,separators=(',',':')),flush=True)


if __name__=='__main__':
    main()
