"""A0 only. Both paths execute the unmodified package, without any shadow."""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from time import perf_counter_ns as now
from hashlib import sha512

HERE = Path(__file__).resolve().parent
P6 = HERE.parents[3]/'research/mie-01/phase-06'
sys.path.insert(0,str(P6))
from run import Product, Meter, usage, LOCK
from fixture import build, h, cmd

if not __debug__:
    raise RuntimeError('Assertions required')
goal='Verify ALPHA and BRAVO against original frame pixels at source PTS.'
hostNames=['mcp','dsh']
wheel='yt_dlp-2026.12.12-py3-none-any.whl'


def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')


def manifest(tree):
    return {str(p.relative_to(tree)):h(p.read_bytes()) for p in sorted(tree.rglob('*')) if p.is_file()}


def prepare(work,supply,py,ew,out):
    root=work/'fixture'
    assert build(root,supply/'rc5.tgz',ew)==LOCK
    assert h((supply/wheel).read_bytes())=='76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974'
    old=supply/'rc3.tgz'
    audit=json.loads((HERE.parent/'RESEARCH_STATE.json').read_text())
    earlier=next(a for a in audit['version_evidence']['artifacts'] if a['version']=='0.7.0-rc.3')
    assert h(old.read_bytes())==earlier['archive_sha256']
    assert 'sha512-'+base64.b64encode(sha512(old.read_bytes()).digest()).decode()==earlier['integrity']
    with tarfile.open(old) as archive:
        archive.extractall(root/'earlier',filter='data')
    assert json.loads((root/'earlier/package/package.json').read_text())['version']=='0.7.0-rc.3'
    assert json.loads((root/'package/package.json').read_text())['version']==LOCK['archive']['version']
    files=manifest(root/'package')
    assert len(files)==216
    with tarfile.open(supply/'rc5.tgz') as archive:
        assert files=={e.name[8:]:h(archive.extractfile(e).read()) for e in archive}
    node=supply/'host'
    assert (node/'package-lock.json').read_bytes()==(HERE/'host-lock/package-lock.json').read_bytes()
    installed={}
    for loc,info in json.loads((node/'package-lock.json').read_text())['packages'].items():
        if loc and (node/loc/'package.json').exists():
            native=json.loads((node/loc/'package.json').read_text())
            assert native['version']==info['version']
            installed[loc]=native['version']
    assert installed['node_modules/@deepseek-ai/dsh']=='0.2.2-rc.5'
    # Keep the driver next to a private link to the locked installation.
    (root/'node_modules').symlink_to(node/'node_modules',target_is_directory=True)
    shutil.copyfile(HERE/'host.mjs',root/'host.mjs')
    src=root/'media/clock.mkv'
    alt=root/'revision.mkv'
    cmd('ffmpeg','-v','error','-copyts','-f','rawvideo','-s','160x96','-pix_fmt','rgb24','-framerate','8',
        '-i',root/'frames.rgb','-itsoffset','5.625','-f','lavfi','-i','sine=frequency=440:sample_rate=16000:duration=2',
        '-itsoffset','5.25','-f','lavfi','-i','sine=frequency=700:sample_rate=16000:duration=2',
        '-i',root/'text.srt','-map','0:v','-map','1:a','-map','2:a','-map','3:s',
        '-vf',r'setpts=40+2*N+eq(N\,3)','-fps_mode','passthrough','-c:v','ffv1','-pix_fmt','bgr0',
        '-threads','1','-c:a','pcm_s16le','-c:s','srt','-fflags','+bitexact','-flags:v','+bitexact','-metadata','title=Revision2',alt)
    assert h(alt.read_bytes())!=LOCK['source']
    for path in (src,alt):
        pts=cmd('ffprobe','-v','error','-show_entries','packet=stream_index,pts,duration','-of','json',path)
        if path==src:
            first=pts
        assert first==pts
    deps=json.loads(cmd(py,'-B','-c','import json,sys,importlib.metadata as m;print(json.dumps(dict(python=sys.version.split()[0],packages={d.name:d.version for d in m.distributions()})))'))
    assert [deps['packages'][x] for x in ['numpy','opencv-python-headless','pillow']]==['2.5.5','5.0.0.93','13.0.0']
    assert not any('://' in k for k in deps['packages'])
    import PIL,psutil
    env=dict(frozen=LOCK,revision=h(alt.read_bytes()),packet_table_sha=h(first),
             earlier_archive=earlier['archive_sha256'],files=files,
             runtime_tree=h(json.dumps(manifest(root/'ew'),sort_keys=True).encode()),
             product=deps,product_python_sha=h(py.read_bytes()),driver_python=sys.version.split()[0],
             psutil=psutil.__version__,Pillow=PIL.__version__,host_dependencies=len(installed),
             host_lock_sha=h((node/'package-lock.json').read_bytes()),
             dsh_installed_versions_sha=h(json.dumps(installed,sort_keys=True).encode()),
             yt_dlp=dict(version='2026.12.12',wheel_sha=h((supply/wheel).read_bytes())),
             whisper_model=None,host_arch=os.uname().machine,kernel=os.uname().release,
             cpu_max=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),
             memory_max=Path('/sys/fs/cgroup/memory.max').read_text().strip())
    save(out/'environment.json',env)
    return root


def space(p):
    files=[f.stat() for f in p.rglob('*') if f.is_file() and not f.is_symlink()]
    return dict(files=len(files),logical=sum(f.st_size for f in files),allocated=sum(f.st_blocks*512 for f in files))


class Client(Product):
    def start(self,kind,old=False):
        if kind=='mcp':
            v=self.rpc('initialize',capabilities={},protocolVersion='2025-11-25',
                       clientInfo=dict(name='a0',version='1'))['serverInfo']['version']
            assert old or v==LOCK['archive']['version']
            tools=self.rpc('tools/list')['tools']
        else:
            v='0.2.2-rc.5'
            tools=self.rpc('schemas')
        schemas={t['name']:t.get('inputSchema',t.get('parameters')) for t in tools}
        assert {'video_open','observation_goal','delivery_request'}<=set(schemas)
        assert old or 'video_text_search' in schemas
        return v,schemas

    def bind(self,src):
        description=self.call('video_open',path=str(src))[0]['text']
        assert 'time_base 1/1000' in description
        self.call('observation_goal',goal=goal)
        self.call('observer_guide',tool='evidence_reference')
        return 'Reused the cached binding.' in description


@contextmanager
def server(root,py,home,cache,kind,stats,old=False,extra=None,yt=None):
    package=root/('earlier/package' if old else 'package')
    home.mkdir()
    cache.mkdir(exist_ok=True)
    cfg=home/'config.json'
    config=dict(pythonPath=str(py),ffmpegPath='/usr/bin/ffmpeg',evidenweftPath=str(root/'ew'),
                compactEvidence=False,ic01=True,disclosureMode='dynamic',purposeGate=True,allowDownloads=False,
                cacheDir=str(cache),sampleFps=5,frameLimit=0,fullSourceIndex=True,fallbackToStatic=True,
                unobservedAxis=True,whisperLanguage='auto')
    config.update(extra or {})
    cfg.write_text(json.dumps(config))
    env=dict(PATH=os.environ['PATH'],HOME=str(home),DSH_HOME=str(home/'dsh'),DSH_TELEMETRY_DISABLED='1',
             PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',NO_PROXY='127.0.0.1')
    if yt:
        env['PYTHONPATH']=str(yt)
    argv=['node',package/'mcp_stdio.js',cfg,root/'media'] if kind=='mcp' else ['node',root/'host.mjs',package,cfg]
    before=usage()
    t=now()
    p=subprocess.Popen(argv,cwd=home,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL,bufsize=0)
    meter=Meter(p)
    try:
        client=Client(p)
        v,schemas=client.start(kind,old)
        stats.update(start_ns=now()-t,reported=v,initial_tools=len(schemas),
                     schema_sha=h(json.dumps(schemas,sort_keys=True).encode()))
        yield client,t,schemas
        stats.update(meter.stats())
    finally:
        meter.done.set()
        close=now()
        p.stdin.close()
        try:
            p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        stats.update(exit=p.returncode,shutdown_ns=now()-close,process_ns=now()-t,
                     cache=space(cache),host_files=space(home/'dsh'))
        stats['cpu_us'],stats['inblock'],stats['oublock']=[a-b for a,b in zip(usage(),before)]
    assert p.returncode==0


def measure(root,py,folder,n,kind,event,out):
    src=root/'media/clock.mkv'
    cache=folder/('upgrade-cache' if event in ('seed','update') else 'original-cache')
    rows=[]
    stats=dict(block=n,host=kind,event=event,rows=rows,status='failed')
    try:
        if event=='update':
            assert (folder/'upgrade-cache').exists()
        with server(root,py,folder/event,cache,kind,stats,event=='seed') as (cl,start,schemas):
            if n==0 and event=='fresh':
                save(out/(kind+'-schemas.json'),schemas)
            stats['reused_binding']=cl.bind(src)
            stats['open_ns']=now()-start
            if event!='seed':
                for i,label in enumerate('AABA' if event=='fresh' else 'A'):
                    t=now() if i else start
                    first,receipt=cl.request(LOCK['items'][label])
                    end=now()
                    rows.append(dict(label=label,first_ns=first-t,complete_ns=end-t,receipt=receipt))
                stats['sequence_ns']=end-start
        stats['status']='ok'
    except Exception as e:
        import traceback
        stats['error']=[type(e).__name__,traceback.extract_tb(e.__traceback__)[-1].lineno]
        if type(e) is RuntimeError:
            stats['tool']=str(e)
    return stats


def pilot(root,py,out,count):
    src=root/'media/clock.mkv'
    original=src.read_bytes()
    digest=LOCK['source']
    with (out/'pilot.jsonl').open('x') as log:
        for n in range(count):
            for kind in hostNames[::(-1 if n%2 else 1)]:
                with tempfile.TemporaryDirectory() as folder:
                    for event in ('fresh','restart','revision','seed','update'):
                        if event=='revision':
                            src.write_bytes((root/'revision.mkv').read_bytes())
                            LOCK['source']=h(src.read_bytes())
                        record=measure(root,py,Path(folder),n,kind,event,out)
                        print(json.dumps(record,separators=(',',':')),file=log,flush=True)
                        print(n,kind,event,record['status'],record.get('error'),record.get('tool'),flush=True)
                        if event=='revision':
                            src.write_bytes(original)
                            LOCK['source']=digest
                        if record['status']!='ok'  :
                            raise RuntimeError('retain failed pilot before diagnosis')


if __name__=='__main__':
    supply,py,ew,out=map(lambda s:Path(s).absolute(),sys.argv[1:5])
    out.mkdir()
    with tempfile.TemporaryDirectory() as work:
        root=prepare(Path(work),supply,py,ew,out)
        pilot(root,py,out,int(sys.argv[5]) if len(sys.argv)>5 else 6)
