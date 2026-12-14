"""Offline independent receipt audit. Optional software/fixture rebuild never starts a host."""
import base64
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median

if not __debug__:
    raise RuntimeError("assertions required")
a = Path(__file__).resolve().parents[1]
r = a / 'receipts'
read = lambda p: json.loads(p.read_bytes())
sha = lambda b: hashlib.sha256(b).hexdigest()
canonical = lambda x: json.dumps(x, sort_keys=True).encode()
lines = lambda p: [json.loads(line) for line in p.read_bytes().splitlines()]
env = read(r/'environment.json')
f = env['frozen']
p6 = a.parents[3]/'research/mie-01/phase-06'
assert f == read(p6/'lock.json')
for path, digest in read(a/'STATUS.json')['sha256'].items():
    assert sha((a/path).read_bytes()) == digest
rows = lines(r/'pilot.jsonl')
excluded = lines(a/'setup/excluded.jsonl')
events = ['fresh','restart','revision','seed','update']
assert [(x['block'],x['host'],x['event']) for x in rows] == [
    (b,h,e) for b in range(6) for h in (['mcp','dsh'] if b%2==0 else ['dsh','mcp']) for e in events]
assert len(excluded)==10 and [(x['host'],x['event']) for x in excluded if x['status']!='ok']==[('dsh','seed')]
for key in [canonical, lambda x:x['process_ns'], lambda x:x['cpu_us']]:
    assert not set(map(key,excluded)).intersection(map(key,rows))
assert len(set(x['process_ns'] for x in rows))==60
assert not {y['complete_ns'] for x in excluded for y in x['rows']} & {
    y['complete_ns'] for x in rows for y in x['rows']}
png, refs, counts = {}, [set(),set(),set()], Counter()
summary = read(r/'summary.json')
for x in rows:
    h,e = x['host'], x['event']
    seed = e=='seed'
    assert x['status']=='ok' and x['exit']==0 and x['samples']>0
    assert x['reused_binding']==(e=='restart')
    assert x['reported']==('0.2.2-rc.5' if h=='dsh' else '0.7.0-ic01' if seed else '0.7.0-rc.5')
    assert x['initial_tools']==(42 if h=='mcp' else 11 if seed else 12)
    if not seed:
        assert sha(canonical(read(r/(h+'-schemas.json'))))==x['schema_sha']
    assert 0 < x['start_ns'] < x['open_ns'] <= x.get('sequence_ns',x['open_ns']) <= x['process_ns']-x['shutdown_ns']
    assert x['cpu_us']>0 and x['rss_peak_B']>0 and x['shutdown_ns']>0
    assert x['inblock']==x['proc_io']['read_bytes']==0
    assert 512*x['oublock']==x['proc_io']['write_bytes']
    assert ''.join(y['label'] for y in x['rows'])==('AABA' if e=='fresh' else '' if seed else 'A')
    if seed:
        continue
    assert x['rows'][0]['first_ns']>x['open_ns']
    assert sum(y['complete_ns'] for y in x['rows'])<=x['sequence_ns']
    for y in x['rows']:
        label,t = y['label'],y['receipt']
        counts[h+'/'+label]+=1
        assert 0<y['first_ns']<y['complete_ns']
        assert t['source']==(env['revision'] if e=='revision' else f['source'])
        truth=f['items'][label]
        assert all(t[k]==truth[k] for k in ('cue','pts','rgb'))
        assert t['stream_pair']==[0,3] and t['offset']==5 and t['time_base']=='1/1000'
        assert t['cue'][0]<=t['pts']<t['cue'][1] and t['pts']==f['frames'][truth['index']]
        assert t['reference_types']==['track_metadata','subtitle','original']
        assert len(set(t['reference_digests']))==3 and t['png_B']>0
        for group,d in zip(refs,t['reference_digests'],strict=True):
            assert re.fullmatch('[a-f0-9]{64}',d)
            group.add(d)
        assert png.setdefault(label,[t['png'],t['png_B']])==[summary['frame_png'][label],t['png_B']]==[t['png'],t['png_B']]
assert counts=={'mcp/A':36,'mcp/B':6,'dsh/A':36,'dsh/B':6}
for h in ('mcp','dsh'):
    controls=read(r/(h+'-checks.json'))
    assert controls['same_url']['hashes']==[f['source'],env['revision']]
    assert controls['same_url']['visits']==[['GET',n] for n in (224855,224855,224867,224867)]
    assert controls['fallback']['subtitle_status']=='completed'
    assert controls['missing_auto']['subtitle_status']=='unavailable'
    assert controls['miss']['total']==0 and controls['miss']['unfiltered_items'][0]['text']=='ALPHA'
    for event,names in [('fresh',['cold','hot','adjacent','return'])]+[(e,[e]) for e in ('restart','revision','update')]:
        g=[x for x in rows if x['host']==h and x['event']==event]
        for i,name in enumerate(names):
            for k in ('first','complete'):
                v=[x['rows'][i][k+'_ns']/1e6 for x in g]
                s=summary['metrics'][h][name][k+'_ms']
                assert [s['p50'], s['p95_observed']]==[round(median(v),3),round(max(v),3)]
pairs=read(r/'pairs.json')['pairs']
pstats=Counter()
assert [(x['repeat'],x['cancel_count']) for x in pairs]==[(i,j) for i in range(6) for j in range(3)]
for x in pairs:
    assert len(x['outcomes'])==2
    for i,y in enumerate(x['outcomes']):
        cancelled=i<x['cancel_count']
        assert y['status']==('cancelled' if cancelled else 'issued')
        assert 0<y['elapsed_ms']<=x['elapsed_ms']
        assert ('first_ms' not in y) if cancelled else (0<y['first_ms']<=y['elapsed_ms'])
        pstats[y['status']]+=1
result=dict(processes=len(rows), seeds=sum(x['event']=='seed' for x in rows), deliveries=counts,
            unique_reference_digests=list(map(len,refs)), png=png, excluded=len(excluded),
            pairs=len(pairs), outcomes=pstats, process_io_matches_wait_blocks=len(rows))

def software(supply,py,ew):
    # Verify package bytes independently before using the pinned synthetic generator.
    versions=read(a.parent/'RESEARCH_STATE.json')['version_evidence']['artifacts']
    for v in ('3','5'):
        data=supply/('rc'+v+'.tgz')
        info=next(x for x in versions if x['version']=='0.7.0-rc.'+v)
        assert sha(data.read_bytes())==info['archive_sha256']
        assert 'sha512-'+base64.b64encode(hashlib.sha512(data.read_bytes()).digest()).decode()==info['integrity']
        with tarfile.open(data) as z:
            assert all(m.isfile() and m.name.startswith('package/') and '..' not in Path(m.name).parts for m in z)
            files={m.name[8:]:sha(z.extractfile(m).read()) for m in z}
            assert len(files)==len(z.getmembers())==info['file_count']
            assert all(files[k]==d for k,d in info['raw_file_sha256'].items())
            if v=='5':
                assert files==env['files'] and len(files)==216
    lock=read(a/'host-lock/package-lock.json')['packages']
    installed={k:read(supply/'host'/k/'package.json')['version'] for k in lock
               if k and (supply/'host'/k/'package.json').exists()}
    assert len(installed)==669 and sha(canonical(installed))==env['dsh_installed_versions_sha']
    assert all(lock[k]['version']==v for k,v in installed.items())
    sys.path.insert(0,str(a))
    from baseline import prepare
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        root=prepare(d,supply,py,ew,d)
        rebuilt=read(d/'environment.json')
        assert rebuilt==env, [k for k in env if rebuilt.get(k)!=env[k]]
        src=root/'media/clock.mkv'
        call=subprocess.check_output
        for source in (src,root/'revision.mkv'):
            base=['ffmpeg','-v','error']
            stamps=[]
            for opt in ([],['-copyts']):
                s=call(base+opt+['-i',source,'-map','0:s:0','-c:s','srt','-f','srt','-'])
                stamps.append(re.findall(r'\d\d:\d\d:\d\d,\d{3}',s.decode()))
            assert stamps==[['00:00:00,375','00:00:01,125','00:00:01,375','00:00:02,125'],
                            ['00:00:05,375','00:00:06,125','00:00:06,375','00:00:07,125']]
            pixels=call(base+['-i',source,'-map','0:v:0','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'])
            assert len(pixels)==12*46080
            for i in range(12):
                frame=pixels[i*46080:(i+1)*46080]
                assert frame==bytes(c%256 for j in range(15360) for c in
                    (j%160+7*i,j//160*2+i,j%160+j//160+11*i))
                for item in f['items'].values():
                    if item['index']==i:
                        assert sha(frame)==item['rgb']
        other=root/'second.srt'
        other.write_text('1\n00:00:05,375 --> 00:00:06,125\n第二轨\n\n')
        for k,opts in [('multi',['-i',other,'-map','0','-map','1:s','-c','copy','-metadata:s:s:0',
                                 'language=eng','-metadata:s:s:1','language=zho']),
                       ('missing',['-map','0:v','-map','0:a','-c','copy'])]:
            out=d/(k+'.mkv')
            call(['ffmpeg','-v','error','-copyts','-i',src,*opts,'-fflags','+bitexact',out])
            for host in ('mcp','dsh'):
                assert sha(out.read_bytes())==read(r/(host+'-checks.json'))[k]['source_sha256']
    return dict(files=len(files),locked_install_locations=len(lock)-1,installed=len(installed),
                environment_equal=True,derived_sources=['multi','missing'],relative_absolute_srt=stamps,
                pipeline_sha=sha((supply/'host/node_modules/@deepseek-ai/dsh-tools/lib/pipeline.js').read_bytes()))

if len(sys.argv)>1:
    result['software']=software(*map(Path,sys.argv[1:]))
print(json.dumps(result,sort_keys=True,indent=2))
