"""Read-only local judge. Do not send this program's private inputs to a repository."""
import base64
from collections import Counter
from dataclasses import replace
from functools import lru_cache
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import traceback
from uuid import uuid4

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / 'docs/research/visureach-system-evolution'
P = ROOT.parent/'PrediLoom'
E = ROOT.parent/'EvidenWeft'
R = 'research/visureach-system-evolution'
sys.path[:0] = [str(HERE.parent/'phase-6'),str(E/R/'phase-7'),str(P/R/'phase-7')]
from test_prefixes import Evidence, Scope, oracle
from test_advice import assess
from shadow import Journal

ROI = (24,32,36,36)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(x):
    return sha(json.dumps(x,sort_keys=True,ensure_ascii=False).encode())


def read(path):
    return json.loads(path.read_bytes())


def cmd(*args, data=None):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, check=True, timeout=60).stdout


@lru_cache(None)
def decode(path, source, ticks, w, h):
    assert sha(path.read_bytes()) == source
    result = json.loads(cmd('ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','frame=pts,duration:stream=time_base,index,width,height','-of','json',path))
    stream, = result['streams']
    assert stream == dict(index=0,width=w,height=h,time_base='1/1000')
    assert tuple(f['pts'] for f in result['frames']) == ticks
    raw = cmd('ffmpeg','-v','error','-noautorotate','-i',path,'-map','0:v:0','-fps_mode','passthrough',
              '-pix_fmt','rgb24','-f','rawvideo','-')
    n = w*h*3
    assert len(raw) == n*len(ticks)
    return {t:Image.frombytes('RGB',(w,h),raw[i*n:(i+1)*n]) for i,t in enumerate(ticks)}


def png(data):
    with Image.open(BytesIO(data)) as im:
        assert im.format == 'PNG'
        return im.convert('RGB')


def body(call):
    return json.loads(call['blocks'][0]['text'])


def calls(r, tool):
    return [c for c in r['trace'] if c['name']==tool]


def events(r, name):
    return [e for e in r['new'] if e['event']==name]


def validate(proof, source, evidence, expected, raw, pts):
    assert proof['video_sha256']==source and proof['source_integrity']=='verified'
    assert proof['semantic_support']=='requires_independent_review'
    for item,(t,ref) in zip(proof['items'],evidence,strict=True):
        assert item['integrity']=='verified' and item['evidence_id']==ref
        assert item['frame']==dict(source_frame=pts.index(t),pts=t,seconds=t/1000,time_base='1/1000')
        assert (item['width'],item['height']) == raw[t].size
        assert item['original_sha256']==item['redecoded_sha256']==expected[t]


def originals(r, raw, source, pts, cache):
    signatures, refs, batches = {}, {}, []
    for c,e in zip(calls(r,'delivery_request'),events(r,'delivery_request'),strict=True):
        head,*images = c['blocks']
        assert source[:16] in head['text'] and e['video_sha256']==source
        stamps = re.findall(r'\bpts=(\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)',head['text'])
        assert sorted(int(s[0]) for s in stamps)==sorted(c['args']['pts'])
        assert len(images)==e['requested']==e['images_delivered']
        ids = []
        for (tick,frame,ref),image,row in zip(stamps,images,e['frames'],strict=True):
            t,i = int(tick),int(frame)
            assert i==pts.index(t)==row['source_frame'] and row['pts']==t and row['time_base']=='1/1000'
            assert image['mimeType']=='image/png' and row['evidence_id']==ref and row['presentation']=='native_rgb_png'
            data = base64.b64decode(image['data'],validate=True)
            assert sha(data)==row['attachment_sha256']
            path, = cache.glob(f'*/{source}-*/native/frame_{i}.png')
            original = path.read_bytes()
            assert sha(original)==row['png_sha256']==r['after']['native'][str(path.relative_to(cache))][-1]
            for picture in (png(data),png(original)):
                assert picture.size==raw[t].size and picture.tobytes()==raw[t].tobytes()
            signatures[t] = [sha(original),sha(data),sha(raw[t].tobytes())]
            refs[t] = ref
            ids.append((t,ref))
        nxt = r['trace'][r['trace'].index(c)+1]
        assert nxt['name']=='claim_verify' and nxt['args']['evidence_ids']==[i for _,i in ids]
        proof = body(nxt)
        validate(proof,source,ids,{t:v[0] for t,v in signatures.items()},raw,pts)
        batches.append((ids,proof))
    assert len(refs)==len(set(refs.values()))
    return signatures,refs,batches


def tracks(r, source, key):
    rc = r['arm']=='rc5'
    seq = calls(r,'video_text_search')
    cues = dict(key['tracks'])['fra' if r['name']=='H2a' else 'deu']
    assert [c['args']['cursor'] for c in seq]==([0,2,0,0,0,0,0,0] if rc else [0,2,4,0,0,0,0])
    for c in seq:
        arg,d = c['args'],body(c)
        assert d['source_sha256']==source and d['metadata_only']
        lo,hi = arg['start']*1000,arg['end']*1000
        def intersects(a,b):
            return a<hi and b>lo if rc else a<=hi and b>=lo
        rows = [dict(start_seconds=a/1000,end_seconds=b/1000,text=s) for a,b,s in cues if intersects(a,b)]
        if arg['channel']=='auto' and not rows:
            assert rc and d['channel']=='asr' and d['status']=='dependency_missing'
            assert d['subtitle_status']=='completed' and not d.get('items')
            continue
        assert d['status']=='completed' and d['channel']=='subtitle'
        assert d['stream']['index']==2 and d['stream']['time_base']=='1/1000' and d['source_time_offset']==4
        assert d['unfiltered_items']==rows
        hits = [x for x in rows if arg['query'].casefold() in x['text'].casefold()]
        i = arg['cursor']
        assert d['cursor']==i and d['total']==len(hits) and d['items']==hits[i:i+2]
        assert d['next_cursor']==(i+2 if i+2<len(hits) else None)
    first = body(seq[0])
    assert first==body(seq[2 if rc else 3])
    result, = calls(r,'evidence_reference')
    refs = body(result)['items']
    assert [i['id'] for i in refs]==[first['result_ref'],first['track_ref']]
    assert [i['allowed_scopes'] for i in refs]==[['subtitle_text'],['stream_metadata']]
    return digest([body(c) for c in seq])


def state(r, raw, source, pts, batches, key):
    cue = body(calls(r,'video_text_search')[0])
    assert cue['stream']['index']==1 and cue['source_time_offset']==8
    assert cue['items']==[dict(start_seconds=9,end_seconds=9.5,text='I saved the document')]
    scope = Scope(source,uuid4().hex,'marker',1,'1/1000',tuple(pts),8000,9750,ROI)
    history = Journal(Evidence(scope))
    history.record_caption(scope,cue)
    tools = {t['name']:t for t in r['tools']}
    assert digest(r['tools'])==r['registry'][2]
    codes = key['markers'][r['name']]

    def compare(book):
        chars = ''.join('-' if t in book.unseen else {'green':'G','gray':'?','red':'R'}[s]
                        for t,s in zip(pts,codes,strict=True))
        exists,first,i = oracle(chars)
        assert book.answer('exists').status==exists
        assert book.answer('first').status==first and book.answer('first').witness==(None if i is None else pts[i])
        assert book.unreadable==tuple(t for t,k in zip(pts,chars) if k=='?')
        assert all(book.answer(k).status=='unknown' for k in ('click','persistence'))
        return [exists,first,i,book.gaps(),book.unreadable,assess(book,tools)]

    prefix = [compare(history.read(scope,1))]
    assert prefix[0][:2]==['unknown']*2
    edges = Evidence(scope)
    for j,(ids,proof) in enumerate(batches,2):
        seen = []
        for (t,ref),item in zip(ids,proof['items'],strict=True):
            colors = raw[t].crop((24,32,60,68)).getcolors(1)
            assert colors and colors[0][0]==36*36
            label = {(24,170,70):'stored',(204,34,68):'draft',(136,136,136):'unreadable'}[colors[0][1]]
            assert label==dict(green='stored',red='draft',gray='unreadable')[codes[pts.index(t)]]
            seen.append((t,ref,label))
            if t in (pts[0],pts[-1]):
                edges.receive(scope,ROI,dict(proof,items=[item]),seen[-1:])
        history.receive(scope,ROI,proof,seen)
        prefix.append(compare(history.read(scope,j)))
    assert list(history.read(scope,2).visual)==[9000] and prefix[1]==compare(history.read(scope,2))
    if r['mode']=='full':
        assert not history.read(scope,3).unseen and edges.unseen==tuple(pts[1:-1])
        assert all(edges.answer(k).status=='unknown' for k in ('first','exists'))
        assert edges.gaps()==[(8250,9250)]
    try:
        history.read(replace(scope,generation=2),1)
    except ValueError:
        pass
    else:
        raise AssertionError('generation')
    return prefix


def pair(d, raw, source, signatures, pts, a, b):
    assert d['source_sha256']==source and d['status']=='completed'
    assert d['original']==[dict(pts=t,seconds=t/1000,time_base='1/1000',source_frame=pts.index(t),
                                png_sha256=signatures[t][0]) for t in (a,b)]
    root = 'pair-'+sha(json.dumps([source,*d['original']],separators=(',',':')).encode())[:20]
    assert d['root']==root and all(j['evidence_roots']==[root] for j in d['judgements'])
    coords = d['coordinate_space']
    assert [coords[x+'_width'] for x in ('analysis','native')]==[320,720]
    assert [coords[x+'_height'] for x in ('analysis','native')]==[171,384]
    c = d['channels']
    p,s,l = c['phase'],c['sift'],c['photometry']
    colors = [np.asarray(raw[t].resize((320,171),Image.Resampling.BILINEAR)) for t in (a,b)]
    gray = [cv2.cvtColor(im,cv2.COLOR_RGB2GRAY) for im in colors]
    edges = [cv2.Canny(im,48,124) for im in gray]
    assert np.mean(edges[0]!=edges[1])==c['edge_xor_fraction_unregistered']
    def hist(rgb):
        hsv = cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV).astype(np.int64)
        bins = hsv // [10,32,32]
        return np.bincount((bins @ [64,8,1]).ravel(), minlength=1152) / (320*171)
    assert abs(np.abs(hist(colors[0])-hist(colors[1])).sum()/2-c['hsv_total_variation'])<1e-10
    x,y = [im.astype(np.float32) for im in gray]
    shift, response = cv2.phaseCorrelate(x.copy(),y.copy(),cv2.createHanningWindow((320,171),cv2.CV_32F))
    np.testing.assert_allclose([*shift,response],[p['dx'],p['dy'],p['phase_response']],atol=1e-5)
    matrix = np.float32([[1,0,shift[0]],[0,1,shift[1]]])
    overlap = cv2.warpAffine(np.ones_like(x),matrix,(320,171))>.999
    assert abs(overlap.mean()-p['overlap'])<1e-7
    mad = np.mean(abs(x-y)/255)
    assert abs(mad-p['raw_mad'])<1e-6
    valid = bool(response>=.15 and overlap.mean()>=.6)
    if overlap.any():
        residual = np.mean(abs(cv2.warpAffine(x,matrix,(320,171))-y)[overlap])/255
        assert abs(residual-p['residual_mad'])<1e-6
        assert abs(residual/max(mad,1e-6)-p['residual_ratio'])<1e-5
    else:
        assert p['residual_ratio'] is None
    assert valid==p['registration_valid']
    assert p['motion_supported']==(valid and p['residual_ratio']<=.45 and math.hypot(*shift)>=.5)
    assert s['inlier_count']==len(s['inlier_pairs'])
    confirmed = (s['mutual_count']>=8 and s['inlier_count']>=8 and s['inlier_fraction']>=.5
                 and min(s['query_hull_coverage'],s['reference_hull_coverage'])>=.05)
    assert s['verified']==confirmed
    if s['inlier_count']:
        assert s['inlier_fraction']==s['inlier_count']/s['mutual_count']
        assert s['distance']==1-s['inlier_fraction']
    if l['validation_mad'] is not None:
        assert l['supported']==(l['gradient_correlation']>=.9 and l['brightness_effect']>=.002
                                and l['validation_mad']<=.012 and l['validation_residual_ratio']<=.35
                                and l['tile_support_fraction']>=.8)
    else:
        assert not l['supported']
    local = c['local']
    if valid:
        assert local['region_frame']=='second' and local['outside_overlap']=='unassessable'
        assert local['valid_pixels']==int(overlap.sum())
    else:
        assert local['state']=='unassessable'
    states = [j['state'] for j in d['judgements']]
    assert states==['supported' if confirmed else 'unassessable',
                    'supported' if p['motion_supported'] else ('unsupported' if valid else 'unassessable'),
                    local['state'],'supported' if l['supported'] else
                    ('unsupported' if l['validation_pixels'] else 'unassessable')]
    if a<1000:
        assert abs(shift[0]-(8 if a==0 else -8))<.4 and p['motion_supported']
    else:
        assert states[0]=='unassessable' and not p['motion_supported']
        if not x.any():
            assert states[:3]==['unassessable']*3
    return [round(shift[0],4),s['inlier_count'],states]


def visual(r, raw, source, pts, signatures, refs, cache):
    bad, good = [body(c) for c in calls(r,'frame_ocr')]
    for item in (bad,good):
        assert item['video_sha256']==source and item['png_sha256']==signatures[0][0]
        assert item['source_frame']==dict(pts=0,seconds=0,time_base='1/1000',source_frame=0)
        assert item['metadata_only']
    assert bad['status']=='failed' and not bad.get('items')
    assert good['status']=='completed' and good['engine']=='tesseract'
    buf = BytesIO()
    raw[0].save(buf,format='PNG')
    tsv = cmd('tesseract','stdin','stdout','-l','eng','tsv',data=buf.getvalue()).decode()
    items = []
    for line in tsv.splitlines()[1:]:
        row = line.split('\t',11)
        if len(row)==12 and row[11].strip() and float(row[10])>=0:
            x,y,w,h = map(int,row[6:10])
            assert 0<=x<x+w<=720 and 0<=y<y+h<=384
            items.append(dict(text=row[11],native_xywh=[x,y,w,h],engine_confidence=float(row[10])))
    assert items==good['items']
    plain = r['mode']=='H4plain'
    if plain:
        assert [i['text'] for i in items]==['NORTH']
    edges = [(1000,1500)] if plain else [(0,500),(500,0),(1000,1500)]
    pairs = [body(c) for c in calls(r,'visual_compare')]
    diagnostics = [pair(d,raw,source,signatures,pts,a,b) for d,(a,b) in zip(pairs,edges,strict=True)]
    assert len({d['root'] for d in pairs})==len(edges)
    ids, hashes = [], []
    if not plain:
        for call,scale in zip(calls(r,'evidence_crop'),[2,3],strict=True):
            d = body(call)
            data = base64.b64decode(call['blocks'][1]['data'],validate=True)
            assert d['parent_evidence_id']==refs[0] and d['parent_png_sha256']==signatures[0][0]
            assert d['video_sha256']==source and d['native_xywh']==[60,262,450,98] and d['scale']==scale
            assert d['source_frame']==d['pts']==0 and d['time_base']=='1/1000'
            size = (450*scale,98*scale)
            assert png(data).size==size==(d['width'],d['height']) and sha(data)==d['attachment_sha256']
            assert png(data).tobytes()==raw[0].crop((60,262,510,360)).resize(size,Image.Resampling.LANCZOS).tobytes()
            ids.append(d['derived_id'])
            hashes.append(sha(data))
        assert ids[0]!=ids[1]
        mixed = body(calls(r,'claim_verify')[-1])
        assert mixed['source_integrity']=='mixed_evidence_scope'
        for item,k in zip(mixed['items'][1:],ids,strict=True):
            assert item['evidence_id']==k and item['crop_pixels_recomputed'] is False
            assert item['parent_verification']==mixed['items'][0] and item['parent_evidence_id']==refs[0]
        assert [e['watched'] for e in events(r,'observation_coverage')]==[4]
    info = body(calls(r,'evidence_reference')[0])['items']
    expected = ([] if plain else [refs[0],*ids])+[good['result_ref']]+[d['result_ref'] for d in pairs]
    assert [i['id'] for i in info]==expected
    assert [i['allowed_scopes'] for i in info]==(
        ([] if plain else [['visual','visual_region'],['visual_region'],['visual_region']])
        +[['ocr_text']]+[['measurement']]*len(edges))
    return dict(ocr_count=len(items),word_recovered=any(i['text']==('NORTH' if plain else 'ORBIT') for i in items),
                boxes=[[i['native_xywh'],i['engine_confidence']] for i in items],
                pair_checks=diagnostics,comparison=digest([hashes,good,pairs]))


def coverage(r, cache, pts):
    file, = cache.glob('*/*/manifest.json')
    manifest = read(file)
    assert manifest['analysis_windows']==3 and manifest['source_frame_count']==33
    assert [i['pts'] for i in manifest['pool']]==pts
    catalog = read(file.parent/'catalog.json')
    d2 = [i['pts'] for i in catalog['frames'] if any(o['dimension_id']=='D2' for o in i['observations'])]
    pages = []
    for c in calls(r,'catalog_search'):
        text = c['blocks'][0]['text']
        arg = c['args']
        hits = sorted(p for p in d2 if 0<=p<=arg['end']*1000)
        i = arg['cursor']
        segment = [int(k) for k in re.findall(r'\bpts=(\d+) ',text)]
        assert segment==hits[i:i+30] and int(text.split()[0])==len(hits)
        if not i:
            pages.append([])
        pages[-1].extend(segment)
    assert pages==[[t for t in sorted(d2) if t<=k] for k in (28000,28000,58000,64000)]
    for call,event,ticks in zip(calls(r,'observation_coverage'),events(r,'observation_coverage'),
                                [[],[0,64000],pts],strict=True):
        text = call['blocks'][0]['text']
        assert event['watched']==len(ticks) and f'this agent watched {len(ticks)}.' in text
        assert [(int(t),int(i)) for t,i in re.findall(r'pts=(\d+) source_frame=(\d+)',text)]==[
            (t,pts.index(t)) for t in ticks]
    return dict(hits=list(map(len,pages)),projection=digest(pages))


def owner(r, source, pts, raw):
    rows = r['adapter']
    assert len(rows)==len(r['arm'].split('+'))
    assert len(r['after']['journals'])==1 and not r['before']['journals']
    assert len(events(r,'observation_revision'))==len(rows)
    prior = []
    for i,(d,e) in enumerate(zip(rows,events(r,'delivery_request'),strict=True)):
        assert d['open']['video_sha256']==source and d['open']['reused_index']==bool(i)
        assert d['native']==rows[0]['native'] and d['id']==rows[0]['id']
        assert [p['revision_id'] for p in d['previous']]==prior
        assert d['saved']['revision_id'] not in prior and d['saved']['evidence_ids']==[d['id']]
        prior.append(d['saved']['revision_id'])
        for proof,rev in zip([*d['proofs'],d['checked']],prior,strict=True):
            assert proof['revision_id']==rev
            validate(proof,source,[(3050,d['id'])],{3050:d['native'][2]},raw,pts)
        data = base64.b64decode(d['image'],validate=True)
        assert png(data).tobytes()==raw[3050].tobytes() and png(data).size==raw[3050].size
        frame, = e['frames']
        assert frame['attachment_sha256']==sha(data) and frame['png_sha256']==d['native'][2]
        assert frame['pts']==3050 and frame['source_frame']==1 and frame['time_base']=='1/1000'
        assert frame['evidence_id']==d['id'] and e['video_sha256']==source
    return [rows[0]['native'][2],sha(data),sha(raw[3050].tobytes())]


def recovery(r, source):
    a = r['adapter']
    assert a['status']=='cancelled' and a['aborted']
    assert a['ledgers']==a['published']==a['stagesLeft']==0
    assert 0<a['windows']==a['reused']<a['total']==3
    for v,hit in zip([a['retry'],a['warm']],[False,True]):
        assert v['video_sha256']==source and v['reused_index']==hit and v['time_base']=='1/1000'
        assert v['source_frames']==33
    assert [e['reused_index'] for e in events(r,'video_open')]==[False,True]
    return {k:a[k] for k in ('times','stagedBytes','windows','reused','published','stagesLeft')}


def judge(work, suite, rows, lock, key):
    reg = read(DOC/'phase-6/replay.json')['registry']
    seen = {}
    def same(group, item):
        assert seen.setdefault(group,item)==item,group

    ids = set()
    report = dict(registry={},controls={},failures=[],checks=Counter(),costs=[],slots=0)
    final = Counter()
    def normalized(r):
        # Keep literal ordering and every input except local path and minted IDs.
        bindings = {}
        def token(k):
            return bindings.setdefault(k, len(bindings))
        result = []
        for call in r['trace']:
            arg = dict(call['args'])
            for k in ('evidence_ids','ids'):
                if k in arg:
                    arg[k] = [token(v) for v in arg[k]]
            for k in ('evidence_id','revision_id'):
                if k in arg:
                    arg[k] = token(arg[k])
            if 'path' in arg:
                arg['path'] = r['name']
            result.append([call['name'],arg])
        return result

    def check(r):
        label, arm, mode, name = [r[k] for k in ('label','arm','mode','name')]
        assert 'failure' not in r and r['clean']
        info = lock['inputs'][name]
        source,pts = info['sha256'],info['pts']
        raw = decode(suite/'media'/(name+'.mkv'),source,tuple(pts),*info['size'])
        cache = work/r['folder']/'cache'
        assert all(r['after']['journals'][k]==v for k,v in r['before']['journals'].items())
        opens = events(r,'video_open')
        assert all(e['video_sha256']==source for e in opens)
        if mode=='cancel':
            report['controls'][label] = recovery(r,source)
            return
        if mode=='owner':
            same('direct_original',owner(r,source,pts,raw))
            report['slots']+=len(r['adapter'])
            report['controls'][label] = [len(d['previous']) for d in r['adapter']]
            return
        family = 'rc5' if arm=='rc5' else 'classic'
        assert r['registry']==reg[family] and ('auto' in r['channels'])==(family=='rc5')
        report['registry'][family] = r['registry']
        same(('requests',family,name,mode),normalized(r))
        if mode in ('stop','full'):
            same(('start',name),normalized(r)[:5])
        if mode=='negative':
            assert r['rejected'] and not r['new'] and not list(cache.glob('*/*/manifest.json'))
            return
        assert len(r['after']['journals'])==1+len(r['before']['journals'])
        hit = label.endswith('-restart') or label in ('switch-1','switch-2') or (
            mode=='replace' and label.endswith('-2'))
        assert [e['reused_index'] for e in opens]==([hit,True] if mode=='switch' else [hit])
        if mode in ('rate','replace'):
            assert opens[0]['sampling']['fps']==(2 if mode=='rate' else 5)
            text = body(calls(r,'video_text_search')[0])
            assert text['source_sha256']==source and text['items'][0]['text']==dict(key['tracks'])[info['streams'][2]][0][2]
            if mode=='rate':
                assert len(list(cache.glob('*/*/manifest.json')))==3
            return
        if mode=='H2':
            same((family,name),tracks(r,source,key))
            assert not events(r,'delivery_request')
            return
        signatures,refs,batches = originals(r,raw,source,pts,cache)
        assert not ids.intersection(refs.values())
        ids.update(refs.values())
        assert signatures
        if hit:
            assert r['before']['native']==r['after']['native']
        if mode in ('direct','switch'):
            manifest = read(next(cache.glob('*/*/manifest.json')))
            assert manifest['time_base']=='1/1000' and manifest['source_frame_count']==len(pts)
            assert 3050 not in {i['pts'] for i in manifest['pool']} and list(refs)==[3050]
            same('direct_original',signatures[3050])
            if mode=='direct':
                assert [q['name'] for q in r['trace']]==['video_open','observation_goal','delivery_request','claim_verify']
            else:
                assert [e['watched'] for e in events(r,'observation_coverage')]==[0,1]
                before,rev,after = [body(c) for c in calls(r,'observation_record')]
                assert before['items']==[] and after['items']==events(r,'observation_revision')
                persisted, = after['items']
                assert all(persisted[k]==v for k,v in rev.items() if k!='result_ref')
                assert persisted['evidence_ids']==[refs[3050]] and persisted['video_sha256']==source
                for c in calls(r,'claim_verify')[1:]:
                    proof = body(c)
                    assert proof['revision_id']==rev['revision_id']
                    validate(proof,source,[(3050,refs[3050])],{3050:signatures[3050][0]},raw,pts)
                report['controls'][label]=dict(index_reused=hit,prior_journals=len(r['before']['journals']))
        elif mode in ('stop','full'):
            assert set(signatures)==({9000} if mode=='stop' else set(pts))
            prefix = state(r,raw,source,pts,batches,key)
            same((name,'prefix'),[prefix[:2],signatures[9000],body(calls(r,'video_text_search')[0])])
            same((name,mode),[prefix,signatures])
            if not label.startswith('P-') and mode=='full':
                final[(prefix[-1][0],prefix[-1][1])]+=1
        elif mode in ('H4','H4plain'):
            diag = visual(r,raw,source,pts,signatures,refs,cache)
            same(mode,[diag,signatures])
            report['controls'][mode]=diag
        elif mode=='H5':
            assert set(signatures)==set(pts) and len(signatures)==33
            cat = coverage(r,cache,pts)
            same(mode,[cat,signatures])
            report['controls'][mode]=cat
        else:
            raise AssertionError('unplanned case')
        report['slots']+=len(signatures)

    for row in rows:
        try:
            check(row)
            report['checks'][row['mode']]+=1
        except Exception as exc:
            print(row['label'],file=sys.stderr)
            traceback.print_exc()
            report['failures'].append([row['label'],type(exc).__name__])
        report['costs'].append([row['label'],row.get('cost')])
    report['H3_complete'] = {'/'.join(k):v for k,v in final.items()}
    return report


def main(work, suite):
    assert __debug__
    run = read(work/'run.json')
    assert not run['development'] and run['lock']==sha((DOC/'phase-7/frozen.json').read_bytes())
    lock = read(suite/'lock.json')
    assert lock==read(DOC/'phase-7/frozen.json')
    keyfile = suite/'key/expected.json'
    assert sha(keyfile.read_bytes())==lock['key_commitment']
    for repo,version in [(P,'92ba4128f3ffb2a328408923cefff536b4d17df1'),
                         (E,'44bb951d51fbf0de272376a2d13255f0f52adc73')]:
        assert not cmd('git','-C',repo,'diff','--name-only',version,'--','.',':(exclude)**/phase-7/**')
    rows = [json.loads(line) for line in (work/'rows.jsonl').read_text().splitlines()]
    assert len({r['label'] for r in rows})==len(rows)==94
    result = judge(work,suite,rows,lock,read(keyfile))
    print(json.dumps(dict(**run,**result),indent=2))
    assert not result['failures']
    assert result['H3_complete']=={'present/first':2,'present/unknown':2,
                                   'absent_on_frame_set/absent_on_frame_set':2,'unknown/unknown':2}


if __name__=='__main__':
    main(*[Path(x).resolve() for x in sys.argv[1:]])
