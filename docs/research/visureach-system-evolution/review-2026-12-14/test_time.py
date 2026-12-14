"""Real FFmpeg mux, ffprobe + pinned EW clock and closed-bound selection. No host."""
from dataclasses import replace
from fractions import Fraction as F
import json
from pathlib import Path
from subprocess import check_output as call
import sys
import tempfile

from lab import BASE, RUNTIME, ew, emit, digest, reject
from temporal import Point, coverage, mapped, half_open, adapt

f=json.loads((BASE/'receipts/environment.json').read_bytes())['frozen']
clock=[Point(f['source'],0,0,i,x,F(1,1000)) for i,x in enumerate(f['frames'])]
out={}
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'runtime').mkdir()
    (root/'runtime/__init__.py').touch()
    hashes={}
    for name in ['clock.py','demand.py']:
        data=ew(RUNTIME,'evidenweft_runtime/'+name)
        (root/'runtime'/name).write_bytes(data)
        hashes[name]=digest(data)
    sys.path.insert(0,tmp)
    from runtime.clock import probe_source
    from runtime.demand import select_bounds
    out['ew']=dict(commit=RUNTIME,files=hashes)
    # Same VFR cadence and cues as A0. Different synthetic pixels and stream order.
    (root/'text.srt').write_text('1\n00:00:05,375 --> 00:00:06,125\nALPHA\n\n2\n00:00:06,375 --> 00:00:07,125\nBRAVO\n\n')
    multi=root/'multi.mkv'
    def ff(*args):
        return call(['ffmpeg','-v','error',*args],timeout=25)
    def probe(path,*args):
        return json.loads(call(['ffprobe','-v','error',*args,'-of','json',path]))
    ff('-copyts','-itsoffset','5.625','-f','lavfi','-i','sine=f=440:r=16000:d=2',
       '-itsoffset','5.25','-f','lavfi','-i','sine=f=700:r=16000:d=2',
       '-f','lavfi','-i','color=blue:s=32x24:r=8:d=1.5',
       '-f','lavfi','-i','color=red:s=32x24:r=8:d=1.5','-i',root/'text.srt',
       '-map','0:a','-map','1:a','-map','2:v','-map','3:v','-map','4:s',
       '-vf',r'setpts=40+2*N+eq(N\,3)','-fps_mode','passthrough','-c:v','ffv1','-threads','1',
       '-c:s','srt','-c:a','pcm_s16le','-fflags','+bitexact','-flags:v','+bitexact',multi)
    streams=probe(multi,'-show_entries','stream=index,codec_type,time_base,start_pts')['streams']
    assert [s['codec_type'] for s in streams]==['audio','audio','video','video','subtitle']
    assert [s['start_pts'] for s in streams]==[5625,5250,5000,5000,5375]
    actual=probe(multi,'-select_streams','v:0','-show_entries',
                 'stream=index,time_base:frame=pts,duration,pkt_duration,stream_index')
    stream=actual['streams'][0]
    assert stream['index']==2 and all(p['stream_index']==2 for p in actual['frames'])
    info,legacy=probe_source(multi)
    assert 'index' not in info and [p['pts'] for p in legacy]==f['frames']
    clock=[Point(info['sha256'],stream['index'],0,i,p['pts'],F(stream['time_base']))
           for i,p in enumerate(actual['frames'])]
    assert info['sha256']==digest(multi.read_bytes())
    relative,absolute=[ff(*opt,'-i',multi,'-map','0:s:0','-f','srt','-').decode() for opt in ([],['-copyts'])]
    assert '00:00:00,375 --> 00:00:01,125' in relative and '00:00:05,375 --> 00:00:06,125' in absolute
    start=F(probe(multi,'-show_entries','format=start_time')['format']['start_time'])
    assert start==5
    mapped_cue=[mapped('local',x,F(1,1000),(0,start),True)[1] for x in [375,1125]]
    assert mapped_cue==[F(5375,1000),F(6125,1000)]
    out['B1']=dict(relative=relative,source=absolute,offset=str(start),mapped=list(map(str,mapped_cue)),
                   double=reject('already_source',mapped,'source',5375,F(1,1000),(0,start),True))
    log=[]
    def fetch(pair):
        lo,hi=select_bounds(legacy,pair)
        log.append(pair)
        return [clock[x['frame']] for x in legacy if lo<=x['pts']<=hi]
    expected=half_open(clock,F(11,2),F(6))
    assert [p.pts for p in expected]==[5500,5875]
    assert adapt(clock,[],fetch)==[] and not log
    closed=adapt(clock,expected,fetch)
    pieces=adapt(clock,[clock[2],clock[4]],fetch)
    assert log==[[5500,5875],[5500,5500],[6000,6000]]
    mutations=[]
    for changes in (dict(stream=3),dict(segment=1),dict(sequence=8),dict(pts=5501),
                    dict(revision='other'),dict(base=F(1,90000))):
        mutations.append(reject('expanded_or_changed',adapt,clock,[clock[2]],
                                lambda _: [replace(clock[2],**changes)]))
    out['B2']=dict(empty_calls=0,legacy_none_control=select_bounds(legacy,None),closed=closed,
                   split=pieces,negative=mutations,expanded=reject('expanded_or_changed',adapt,clock,
                   [clock[2],clock[4]],lambda _:clock[2:5]))
    def relation(lo,hi,guard):
        gap=max(lo,mapped_cue[0])-min(hi,mapped_cue[1])
        return 'nominal' if gap<0 else 'possible' if gap<guard else 'none'
    result=[relation(F(6125,1000),F(6375,1000),g) for g in (0,F(1,1000))]
    assert result==['none','possible']
    out['B3']=result
    last=actual['frames'][-1]
    raw=last.get('duration',last.get('pkt_duration'))
    assert raw is None and legacy[-1]['duration']==.25
    end=coverage(clock[-1],raw,F(1,4))
    assert end['observed_span']=='UNKNOWN' and end['internal_end']=='8'
    out['B4']=dict(raw_last=last,ew_internal=info['end'],contract=end,
                   duplicate=reject('legacy_clock',adapt,clock[:-1]+[replace(clock[-1],pts=7500)],[],fetch),
                   reversal=reject('legacy_clock',adapt,clock[:-1]+[replace(clock[-1],pts=100)],[],fetch),
                   discontinuity=reject('domain',adapt,clock[:-1]+[replace(clock[-1],segment=1)],[],fetch),
                   missing=reject('unknown_point',replace,clock[-1],pts=None))
    resource=root/'tone.wav'
    ff('-f','lavfi','-i','sine=f=700:r=48000:d=2','-fflags','+bitexact',resource)
    audio=probe(resource,'-show_entries','stream=index,time_base')['streams'][0]
    assert audio==dict(index=0,time_base='1/48000')
    anchor=(0,F(5250,1000))
    value=mapped('local',48000,F(audio['time_base']),anchor,True)[1]
    assert value==F(25,4)
    out['B5']=dict(streams=streams,selected=stream,revision=info['sha256'],audio=audio,
                   independent=digest(resource.read_bytes()),synthetic_anchor_seconds=str(anchor[1]),
                   mapped=str(value),unverified=reject('no_anchor',mapped,'local',48000,F(1,48000),None,False))
    delivered=[clock[2],clock[4]]
    gaps=[p.pts for p in half_open(clock,F(11,2),F(6001,1000)) if p not in delivered]
    assert gaps==[5875]
    out['B6']=dict(delivered=[p.pts for p in delivered],unseen=gaps,between='UNKNOWN')
emit(out)
