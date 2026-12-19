"""Cold install, fallback, isolation and native tool compatibility. No external services."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from validate04 import Client, PLUGIN


@contextmanager
def job(media, profile, **options):
    with TemporaryDirectory() as name:
        path = Path(name)
        client = Client(path,media,profile,**options)
        try:
            yield client
        finally:
            client.stop()
        assert not list(path.glob('visureach-*'))


def fixture(path, codec, filters=(), duration=4):
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                    f'testsrc2=size=640x360:rate=24:duration={duration}',*filters,
                    '-fps_mode','passthrough','-c:v',codec,'-g','16','-bf','3',
                    '-colorspace','bt709','-color_range','tv',str(path)],check=True)


def trace(c):
    return [json.loads(x) for x in c.events.read_text().splitlines() if x.startswith('{')]


def snapshot(c,path,extended=False):
    info = c.open(path)
    n = info['source_frames']
    pts = c.text('frame_addresses',ordinals=list(range(n)))['pts']
    assert len(pts)==n and all(x<y for x,y in zip(pts,pts[1:]))
    if 'vfr' in path.name:
        assert len({b-a for a,b in zip(pts,pts[1:])})>1
    answers = {}
    ops = ['dacf','R0','R0']
    if extended:
        ops += ['R1','R3','R4','E','amr','spatial','full','gap']
    for op in ops:
        lo,hi = (pts[0],pts[-1]) if op in ('dacf','full','gap') else (pts[60],pts[66])
        extra = {'roi':[2,5,140,82]} if op=='amr' else {}
        v = c.text('observe',operation=op,lo=lo,hi=hi,limit=1,**extra)
        assert v['evidence']=='NOT_OBSERVED' and v['outside']=='NOT_COMPUTED' and v['status']=='COMPUTED'
        if op in answers:
            assert answers[op]==v['whole_result_sha256'] and v['accounting']['new']==0
        answers[op] = v['whole_result_sha256']
    events = [e for r in trace(c) for e in r['events']]
    seal, = [e['bgr'] for e in events if e['kind'] in ('seals','fused')]
    return (dict(clock=info['clock'],keys=trace(c)[0]['keys'],frames=n,bgr=seal,answers=answers),
            info,events)


def comparisons(root):
    fixtures = [('cfr','libx264',()),('vfr','libx264',('-vf',"select='not(eq(mod(n,7),3))'")),
                ('offset','libx264',('-output_ts_offset','3.25')),('other','mpeg4',())]
    for name,codec,opts in fixtures:
        path = root/(name+'.mp4')
        fixture(path,codec,opts)
        with job(root,'D1') as c:
            baseline,_,_ = snapshot(c,path,name=='cfr')
        with job(root,'F') as c:
            measured,v,events = snapshot(c,path,name=='cfr')
            assert baseline==measured
            if name=='other':
                assert v['profile']=='D1' and any(e['kind']=='fusion_fallback' for e in events)
            elif name=='cfr':
                assert v['profile']=='F' and any(e['kind']=='bounded' and not e['reject'] for e in events)
        emit(test=name,profile=v['profile'],reference_equal=True,**baseline)
        if name=='cfr':
            # A transport-only negative control. Keep the production files untouched.
            fake = root/'fake'
            fake.mkdir()
            (fake/'av.py').write_text("__version__ = 'incompatible'\n")
            before = os.environ.get('PYTHONPATH','')
            try:
                os.environ['PYTHONPATH'] = str(fake)+os.pathsep+before
                with job(root,'F') as c:
                    rejected,_,events = snapshot(c,path)
                assert all(v==baseline['answers'][k] for k,v in rejected['answers'].items())
                assert events[-2]['reject']=='decoder_version' and events[-1]['kind']=='walk'
                emit(test='seek_rejected',reason=events[-2]['reject'],walk_equal=True)
            finally:
                os.environ['PYTHONPATH'] = before
            # Corrupt only the packet copy after decode and before validation.
            with job(root,'G') as c:
                shim = c.root/'ffmpeg'
                ffmpeg = shim.read_text()
                prefix = ffmpeg[:ffmpeg.index('os.execv')]
                shim.write_text(prefix+"""import subprocess
ret = subprocess.call(['/usr/bin/ffmpeg',*sys.argv[1:]])
if sys.argv[-1]=='packets.crc':
    with open('packets.crc','a') as f: f.write('bad\\n')
sys.exit(ret)
""")
                rejected,v,events = snapshot(c,path)
                assert v['profile']=='D1' and events[1]['kind']=='host_identity'
                assert any(e['kind']=='fusion_fallback' for e in events)
                assert rejected['bgr']==baseline['bgr'] and rejected['clock']==baseline['clock']
                assert all(v==baseline['answers'][k] for k,v in rejected['answers'].items())
                emit(test='packet_drift',discarded=True,compatibility_equal=True)


def compatibility(root):
    video = root/'cfr.mp4'
    with job(root,'B',legacy=True) as c:
        c.call('initialize')
        c.tool('video_open',path=str(video))
        expected = [c.tool(t) for t in ('catalog_search','wave_query')]
    with job(root,'B') as c:
        v = c.open(video)
        a = c.text('frame_addresses',ordinals=[72,60,72])
        hi,lo,same = a['pts']
        assert lo<hi==same
        kw = dict(pts=[lo,hi],reason='Inspect two authorized native images')
        c.tool('delivery_request',bad=True,**kw)
        c.tool('observation_goal',goal='Test native images for a comparison')
        proof,ids = c.proof([lo,hi],v)
        assert c.text('locate')['status']=='DISABLED'
        req = dict(sha256=v['video_sha256'],stream=0,time_base=list(map(int,v['time_base'].split('/'))),
            span=[lo,hi],queries=[dict(id='q',text='motion',object='a',hypothesis='b')],
            budget=dict(broad=2,local=0,radius_pts=10,per_query=1,pairs=2),low_below=0)
        ak = c.text('locate',request=req)
        assert ak['status']=='disabled' and not ak['candidates'] and ak['proposal_only']
        cap = c.text('retrieve',form={'questions':[],'excluded':[]})
        if os.environ.get('Q5_PL'):
            assert cap['advisory_only'] and not cap['candidates'] and cap['evidence']=='NOT_OBSERVED'
        else:
            assert cap['status']=='DISABLED'
        blocks = c.tool('source_resample',start=0,end=1,count=2,reason='Verify the opening pair')
        assert len(blocks)==3
        assert expected==[c.tool(t) for t in ('catalog_search','wave_query')]
        assert (c.root/'launches').read_text().splitlines().count('clock')==1
        assert c.text('claim_verify',evidence_ids=ids)['source_integrity']=='verified'
        c.tool('observation_goal',goal='Start a different task over the same video')
        assert c.text('claim_verify',evidence_ids=ids)['source_integrity']=='failed'
        assert c.text('video_close')['closed']
        c.tool('frame_addresses',ordinals=[1],bad=True)
        c.text('video_open',path=str(video))
        c.tool('delivery_request',bad=True,**kw)
        c.text('video_open',path=str(root/'other.mp4'))
        assert c.text('claim_verify',evidence_ids=ids)['source_integrity']=='failed'
        c.tool('observe',operation='R0',lo=0,hi=5,profile='F',bad=True)
        c.tool('frame_addresses',ordinals=[1],bad=True)
        emit(test='native',catalogue_wave_equal=True,promotion_reprobes=0,
             prediloom=cap.get('catalog_pin',cap['status']),locator=ak['status'],proof=proof,
             goal_isolation=True,source_isolation=True,resampled=2,closed=True)
    with job(root,'B',extras={'timeoutMs':1}) as c:
        c.tool('video_open',bad=True,path=str(video))
        assert not list(c.root.glob('visureach-*'))
        emit(test='deadline',clean=True)
    with job(root,'B') as c:
        c.open(video)
        with video.open('ab') as f:
            f.write(b'changed')
        c.tool('frame_addresses',bad=True,ordinals=[0])
        assert not list(c.root.glob('visureach-*'))
        emit(test='revision',closed=True)


def emit(**kw):
    print(json.dumps(kw,separators=(',',':')),flush=True)


if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        comparisons(root)
        compatibility(root)
