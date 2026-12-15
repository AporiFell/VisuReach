"""Original synthetic fixtures only. Independent whole-stream FFmpeg RGB oracle."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from PIL import Image, ImageDraw
from adapt import HERE

sys.path.insert(0,str(HERE.parent/'phase-7'))
from freeze import make, stamp


def sha(data):
    return hashlib.sha256(data).hexdigest()


def call(*args):
    return subprocess.check_output(args, timeout=90)


def mux(path, *args):
    call('ffmpeg','-nostdin','-v','error',*args,'-threads','1','-fflags','+bitexact',path)


def create(root):
    root.mkdir(mode=0o700)
    media = root/'media'
    media.mkdir()
    key = root/'key'
    key.mkdir()
    frames = []
    for i in range(12):
        pic = Image.new('RGB',(192,108),'#a8ddd3')
        ImageDraw.Draw(pic).rectangle((i*11,26,i*11+40,62),'#992d2c')
        frames.append(pic)
    make(root,'H1',frames,[3000,3050,3200,3250,3300,3500,3550,3600,3700,3750,3800,3850],'20')
    (media/'H1.mkv').rename(media/'vfr.mkv')
    shutil.copy(key/'vfr-stage.mkv',media/'noduration.mkv')
    src = ['-f','lavfi','-i','testsrc2=size=160x90:rate=10:duration=']
    h264 = ['-c:v','libx264','-g','20','-bf','2','-pix_fmt','yuv420p','-flags:v','+bitexact']
    for name,seconds in [('short',6),('long',120)]:
        mux(media/(name+'.mkv'),*src[:-1],src[-1]+str(seconds),*h264)
    audio = ['-f','lavfi','-i','sine=frequency=460:sample_rate=44100:duration=6']
    mux(media/'multi.mkv',*audio,'-i',media/'short.mkv','-i',media/'vfr.mkv',
        '-map','0:a','-map','1:v','-map','2:v','-c:v','copy','-c:a','pcm_s16le')
    def srt(file,words,step):
        path = key/(file+'.srt')
        def fmt(ms):
            return f'00:{ms//60000:02}:'+stamp(ms%60000)[6:]
        path.write_text(''.join(f'{i+1}\n{fmt(step*i)} --> {fmt(step*i+step-10)}\n{word}\n\n'
                                for i,word in enumerate(words)))
        return path
    one=srt('first',['Moon' if i%3 else 'Pause' for i in range(16)],250)
    two=srt('second',['Soleil']*16,250)
    many=srt('large',['Moon' if i%5 else 'Pause' for i in range(2048)],50)
    bad=srt('bad',['valid','zero','Moon'],300)
    bad.write_text(bad.read_text().replace('00:00:00,590','00:00:00,300')+'4\ninvalid timing\nbroken\n\n')
    for name,tracks in [('text',[one,two]),('swap',[two,one]),('large',[many]),('bad',[bad])]:
        args=['-i',media/('long.mkv' if name=='large' else 'short.mkv'),*audio]
        for tr in tracks:
            args+=['-i',tr]
        args+=['-map','0:v','-map','1:a']
        for i in range(len(tracks)):
            args+=['-map',str(i+2)+':s']
        mux(media/(name+'.mkv'),*args,'-c:v','copy','-c:a','pcm_s16le','-c:s','srt')
    manifest={}
    for path in sorted(media.glob('*.mkv')):
        info=json.loads(call('ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_streams',
            '-show_entries','frame=pts,pts_time,pkt_duration,duration,key_frame:stream=index,width,height,time_base',
            '-of','json',path))
        stream,=info['streams']
        fs=info['frames']
        body=[[f['pts'],f['pts_time'],f.get('duration',f.get('pkt_duration'))] for f in fs]
        seal=dict(count=len(fs),base=stream['time_base'],stream=stream['index'],source=sha(path.read_bytes()),
                  digest=sha(json.dumps(body,separators=(',',':')).encode()))
        n=stream['width']*stream['height']*3
        proc=subprocess.Popen(['ffmpeg','-v','error','-i',path,'-map','0:v:0','-fps_mode','passthrough',
                               '-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
        rgb=[sha(proc.stdout.read(n)) for f in fs]
        assert not proc.stdout.read() and proc.wait()==0
        manifest[path.stem]=dict(seal=seal,pts=[r[0] for r in body],rgb=rgb,bytes=path.stat().st_size,
                                 keys=[i for i,f in enumerate(fs) if f['key_frame']],
                                 missing=sum(r[2] is None for r in body))
    (root/'oracle.json').write_text(json.dumps(manifest))
    print([(k,v['seal']['count'],v['seal']['stream'],v['missing']) for k,v in manifest.items()])


if __name__=='__main__':
    create(Path(sys.argv[1]).resolve())
