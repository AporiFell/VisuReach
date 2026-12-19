"""Black-box stdio runner. No runtime access to historical outputs or sidecars."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import re
import resource
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread, Event
import time

import psutil

HERE = Path(__file__).resolve().parent
PLUGIN = Path(os.environ.get('SHARED_PLUGIN',HERE.parents[2]/'video_observer_offline060')).resolve()
SOURCES = {'298':'4ZK-m01XSQ8','381':'GWNzRtKzIRA','644':'EVBCLAaflaw','H04':'1sTQOxXFO44'}
SCHEDULE = [('644','F'),('381','B'),('H04','D1'),('298','G'),
            ('644','D1'),('H04','G'),('644','B')]
NOW = time.monotonic


def rounds(n):
    yield from [('R0',60,72),('R0',60,72),('R0',58,83),('R3',60,66),('R4',60,66),
                ('amr',58,83),('dacf',0,n-1),('R0',n//2,n//2+13)]
    for seed in (19202,31903):
        i = random.Random(seed).randrange(n//3,2*n//3)
        yield 'R0',i,i+13
        if seed == 19202:
            yield 'R0',i,i+13
    yield 'R0',n-23,n-10


def cost():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(wall=NOW(),cpu=usage.ru_utime+usage.ru_stime,
                read=usage.ru_inblock*512,write=usage.ru_oublock*512)


def sample(pid, folder, done, peaks):
    proc = psutil.Process(pid)
    while not done.is_set():
        rss = pss = disk = 0
        try:
            for child in [proc,*proc.children(recursive=True)]:
                try:
                    info = child.memory_full_info()
                    rss += info.rss
                    pss += info.pss
                except (OSError,psutil.Error):
                    continue
            for path in folder.rglob('*'):
                if not path.is_symlink() and path.is_file():
                    disk += path.stat().st_blocks*512
        except (OSError,psutil.Error):
            pass
        peaks['samples'] += 1
        for key, v in zip(('rss','pss','disk'),(rss,pss,disk)):
            peaks[key] = max(peaks[key], v)
        done.wait(.1)


def meter(folder):
    # Count actual source decodes, including any failed fused pass and independent proofs.
    for name in ('ffmpeg','ffprobe'):
        wrapper = folder/name
        wrapper.write_text(f'''#!{sys.executable}
import os,sys
from pathlib import Path
part = "clock" if "-show_frames" in sys.argv else "header"
if "{name}" == "ffmpeg":
    part = "png" if sys.argv[-1].endswith(".png") else "analysis"
    os.environ['FFREPORT'] = 'file='+str(Path(__file__).with_name(part+str(os.getpid())+".log"))+':level=40'
with Path(__file__).with_name("launches").open("a") as stream:
    print(part, file=stream)
os.execv("{shutil.which(name)}",["{name}",*sys.argv[1:]])
''')
        wrapper.chmod(0o700)


def decodes(root):
    counts = dict(analysis=[],png=[])
    for kind, series in counts.items():
        for p in sorted(root.glob(kind+'*.log'),key=lambda x:x.stat().st_mtime_ns):
            s = p.read_text(errors='replace')
            match = re.search(r'Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors',s)
            assert match and int(match[3]) == 0, s[-900:]
            series.append(int(match[2]))
    launches = (root/'launches').read_text().splitlines()
    for key in ('analysis','png'):
        assert len(counts[key]) == launches.count(key)
    counts.update(header=launches.count('header'), clock=launches.count('clock'))
    return counts


class Client:
    def __init__(self, root, media, profile, *, extras=None, plugin=PLUGIN, legacy=False):
        self.root = root
        self.events = root/'events'
        self.seq = 0
        self.calls = []
        meter(root)
        config = dict(cacheDir=str(root/'cache'), pythonPath=sys.executable, guide=False,
                      compactEvidence=False, ffmpegPath=str(root/'ffmpeg'))
        if not legacy:
            config['sharedExecution'] = dict(evidenWeft=os.environ['Q5_EW'], profile=profile,
                diagnostics=True, prediLoom=os.environ.get('Q5_PL'), **(extras or {}))
        (root/'config.json').write_text(json.dumps(config))
        env = dict(os.environ,TMPDIR=str(root),PATH=str(root)+os.pathsep+os.environ['PATH'])
        self.before = cost()
        with self.events.open('wb') as log:
            self.p = subprocess.Popen(['node',plugin/'mcp_stdio.js',root/'config.json',media],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,env=env,cwd=root)
        self.peaks = dict(rss=0,pss=0,disk=0,samples=0)
        self.done = Event()
        self.watch = Thread(target=sample,args=(self.p.pid,root,self.done,self.peaks),daemon=True)
        self.watch.start()

    def call(self,method,**args):
        self.seq += 1
        payload = dict(jsonrpc='2.0',id=self.seq,method=method,params=args)
        self.p.stdin.write(json.dumps(payload).encode()+b'\n')
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        assert line, self.events.read_text()[-1800:]
        result = json.loads(line)
        assert result['id']==self.seq
        return result['result']

    def tool(self,name,bad=False,**args):
        val = self.call('tools/call',name=name,arguments=args)
        assert bool(val.get('isError'))==bad,(name,str(val)[:360],self.events.read_text()[-800:])
        blocks = val['content']
        return blocks

    def text(self,name,**args):
        return json.loads(self.tool(name,**args)[0]['text'])

    def stop(self):
        self.p.stdin.close()
        try:
            assert self.p.wait(timeout=20)==0
        finally:
            self.done.set()
            self.watch.join()
        return {key:v-self.before[key] for key,v in cost().items()}

    def open(self,path):
        self.call('initialize',protocolVersion='2025-11-25')
        tools = [v['name'] for v in self.call('tools/list')['tools']]
        assert {'observe','retrieve','locate','frame_addresses','delivery_request','claim_verify',
                'catalog_search','source_resample','video_close'} <= set(tools)
        v = self.text('video_open',path=str(path))
        assert not v['reused_index'] and v['catalogue']=='NOT_COMPUTED'
        return v

    def proof(self,addresses,info):
        lead,*images = self.tool('delivery_request',pts=addresses,reason='Compare the two native source images.')
        ids = re.findall(r'evidence_id=(\S+)',lead['text'])
        assert len(ids)==len(images)==len(addresses)==2
        data = [base64.b64decode(b['data'],validate=True) for b in images]
        assert all(b[:8]==b'\x89PNG\r\n\x1a\n' for b in data)
        attachments = [sha256(b).hexdigest() for b in data]
        v = self.text('claim_verify',evidence_ids=ids)
        assert v['source_integrity']=='verified' and v['video_sha256']==info['video_sha256']
        assert v['semantic_support']=='requires_independent_review'
        receipts = []
        for item, i, pts, eid in zip(v['items'],[60,72],addresses,ids,strict=True):
            frame = item['frame']
            assert item['integrity']=='verified' and item['evidence_id']==eid
            assert frame['pts']==pts and frame['source_frame']==i and frame['time_base']==info['time_base']
            assert (item['width'],item['height'])==(info['width'],info['height'])
            assert item['original_sha256']==item['redecoded_sha256']
            receipts.append(item['original_sha256'])
        ledger, = (self.root/'cache/active-journal-v3').glob('*.jsonl')
        rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
        row, = [r for r in rows if r['event']=='delivery_request']
        goal, = [r for r in rows if r['event']=='goal']
        assert row['task_id']==goal['task_id'] and row['video_sha256']==info['video_sha256']
        assert [f['attachment_sha256'] for f in row['frames']]==attachments
        assert [f['png_sha256'] for f in row['frames']]==receipts
        assert [f['evidence_id'] for f in row['frames']]==ids
        return dict(attachments=attachments,originals=receipts,addresses=addresses,
                    integrity='verified',semantic=v['semantic_support']),ids


def run(media, case, profile):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        c = Client(root,media,profile)
        try:
            info = c.open(media/(SOURCES[case]+'.mp4'))
            n = info['source_frames']
            start = c.before['wall']
            opened = NOW()-start
            c.tool('observation_goal',goal='Verify two native images and compare independent measurements.')
            steps = []
            for k,(op,i,j) in enumerate(rounds(n),1):
                before = NOW()
                pts = c.text('frame_addresses',ordinals=[i,j])['pts']
                val = c.text('observe',operation=op,lo=pts[0],hi=pts[1],limit=1)
                assert val['status']=='COMPUTED' and val['outside']=='NOT_COMPUTED'
                assert val['evidence']=='NOT_OBSERVED'
                if op=='dacf':
                    assert val['total']==val['accounting']['edges']==n-1
                steps.append(dict(k=k,answer=[op,*pts,val['whole_result_sha256'],val['accounting']],
                                  total=val['total'],wall=NOW()-before,elapsed=NOW()-start))
                if k==1:
                    proof,_ = c.proof(pts,info)
                    verified = NOW()-start
            assert c.text('video_close')['closed']
        finally:
            elapsed = c.stop()
        assert not list(root.glob('visureach-*'))
        report = [json.loads(line) for line in c.events.read_text().splitlines()]
        assert [r['stage'] for r in report]==['open']+12*['observe']
        events = [v for row in report for v in row['events']]
        work = decodes(root)
        legs = [v for v in events if v['kind']=='bounded']
        assert all(v['reject'] is None for v in legs)
        work['seek'] = [v['decoded'] for v in legs]
        work['total'] = sum(sum(work[k]) for k in ('analysis','seek','png'))
        assert len(work['png'])==3
        return dict(case=case,profile=profile,open=info,opened=opened,proof=proof,verified=verified,
                    steps=steps,cost=elapsed,peaks=c.peaks,decode=work,keys=report[0]['keys'],
                    events=events,retained=report[-1]['counters'])


if __name__ == '__main__':
    for case, profile in (SCHEDULE if len(sys.argv)==2 else [sys.argv[2:]]):
        row = run(Path(sys.argv[1]).resolve(), case, profile)
        print(json.dumps(row,separators=(',',':')),flush=True)
        print(case,profile,row['open']['profile'],round(row['cost']['wall'],2),row['decode'],file=sys.stderr)
