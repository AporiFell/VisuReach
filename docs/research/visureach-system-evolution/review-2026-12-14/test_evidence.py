"""All legacy bytes here are synthetic. No historical delivery is reconstructed."""
import io
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
from lab import BASE, W, digest, emit, ew, reject
from evidence import bind_import, canonical, counts, identity, project, roots, unique

env = json.loads((BASE/'receipts/environment.json').read_bytes())
f = env['frozen']
src = f['source']
clock = [dict(segment=0,pts=x) for x in f['frames']]


pngs={}


def png(i, level, crop=False):
    rgb = bytes(c%256 for y in range(96) for x in range(160) for c in (x+7*i,2*y+i,x+y+11*i))
    assert digest(rgb)==f['items']['A' if i==2 else 'B']['rgb']
    im = Image.frombytes('RGB',(160,96),rgb)
    b = io.BytesIO()
    if crop:
        im=im.crop((1,1,9,9))
    im.save(b,'PNG',compress_level=level)
    assert Image.open(b).tobytes()==im.tobytes()
    sha=digest(b.getvalue())
    pngs[sha]=dict(width=im.width,height=im.height,level=level,rgb=digest(im.tobytes()),frame=i)
    return sha


a=dict(schema='mie.evidence.v2.draft1',domain='fixture',source=src,revision=src,stream=0,
       segment=0,sequence=2,pts=5500,base='1/1000',duration=250,mapping='source.v1',
       operation='original',algorithm='rgb.v1',parameters={'level':1},roi=None,
       parents=[],inputs=[src],output=png(2,1))
b=dict(a,sequence=6,pts=6500,output=png(6,1))


def derive(op, *parents, **kw):
    refs=[dict(role='frame'+str(i),node=identity(n)) for i,n in enumerate(parents)]
    return dict(dict(a,operation=op,algorithm=op+'.v1',parents=refs,
                     inputs=[n['output'] for n in parents],output=digest(op.encode())),**kw)


o=derive('ocr',a,output=digest(b'[]'))
crop=derive('crop',a,roi=[1,1,8,8],output=png(2,1,True))
attachment=derive('attachment',a,parameters={'level':9},output=png(2,9))
pair=derive('pair',a,b)
original=identity(a)
graph={identity(n):n for n in (a,o,crop,attachment)}
cluster={src:'content-A',env['revision']:'content-A'}
before=counts(graph,cluster,[original])
after=counts(graph,cluster,[original,original])
assert before==dict(objects=4,visual=1,clusters=1,deliveries=1)
assert after==dict(before,deliveries=2)
assert counts(graph,{},[])['clusters']=='UNKNOWN'
assert pngs[a['output']]['rgb']==pngs[attachment['output']]['rgb']
assert len({n['output'] for n in (a,crop,attachment)})==3

# Synthetic legacy envelope and row bytes. Historical constants are required by the EW schema.
common=dict(asset=src,anchor=dict(stream=0,pts=5500,time_base='1/1000',duration=250),
            span=dict(start='11/2',end='23/4',guard='0'),history=['synthetic compatibility only'],
            quality='synthetic',root=src+':0:5500:1/1000')
visual=dict(common,channel='visual',scope='visual_region',method='fixture',ref='ev-synthetic',
            parent=None,raw=dict(source_frame=2,rgb_sha256=f['items']['A']['rgb']),
            payload=dict(indicator='unknown',roi_xywh=[0,0,160,96],png_sha256=a['output'],
                         attachment_sha256=attachment['output']))
visual['id']=digest(canonical(visual))
ocr=dict(common,channel='ocr',scope='ocr_text',method='fixture',ref='vo-synthetic',
         parent=visual['id'],raw=dict(frame=2,png_sha256=a['output']),payload=dict(items=[]))
ocr['id']=digest(canonical(ocr))
rows=[json.dumps(x,sort_keys=False).encode() for x in (visual,ocr)]
legacy=dict(schema='phase2.v1',case='indicator',source=src,media_id='ew-'+src,
            audit='88d7bfed8f00f789d9249eb2f57b89075ee62c41',plugin_tree='e96d93da65894ae874970df38c42c74f0abcd8a1',
            request=common['span'],speech_control='simulated',observations=[visual,ocr],
            attempts=[dict(tool='fixture',state='verified',why='synthetic compatibility')],
            finding=dict(cues=[],links=[],visual_roots=1,status_indicator='unresolved',
                         button_press='unknown',persisted='unknown'))
prefix='docs/research/visureach-system-evolution/phase-2/'
hashes={}
with TemporaryDirectory() as t:
    for path in ['check_receipts.py','evidence.schema.json']:
        content=ew(W,prefix+path)
        hashes[path]=digest(content)
        (Path(t)/path).write_bytes(content)
    def validate(obj):
        return subprocess.check_output([sys.executable,'-B',Path(t)/'check_receipts.py'],
                                       input=json.dumps(obj).encode()+b'\n').decode().strip()
    assert validate(legacy)=='1 local synthetic receipts validated'
    projections=[]
    bindings=[]
    restored=[]
    for raw,n in zip(rows,[a,o]):
        binding=bind_import(raw,n,clock,legacy,graph)
        bindings.append(binding)
        meta,data=project(raw,binding,n,clock)
        assert meta['representable'] and data==raw
        projections.append(meta)
        restored.append(json.loads(data))
    assert validate(dict(legacy,observations=restored))=='1 local synthetic receipts validated'

wrong=dict(ocr,parent='0'*64)
bad_parent=reject('legacy_parent',bind_import,canonical(wrong),o,clock,
                  dict(legacy,observations=[visual,wrong]),graph)
refusals=[]
for n,c,code in [
    (pair,clock,'multiple_parents'),(dict(a,duration=None),clock,'unknown_duration'),
    (a,clock+[clock[-1]],'duplicate_pts'),(a,clock+[dict(segment=1,pts=1)],'segments'),
    (dict(a,mapping='local'),clock,'clock'),(a,list(reversed(clock)),'nonmonotonic'),
    (dict(a,algorithm='rgb.v2'),clock,'changed')]:
    meta,data=project(rows[0],bindings[0],n,c)
    assert data is None and meta['reason']==code
    refusals.append(meta)
reject('legacy_bytes',project,rows[0]+b' ',bindings[0],a,clock)
vectors={'ordered':pair,'reversed':derive('pair',b,a),
         'role':dict(pair,parents=[dict(pair['parents'][0],role='left'),pair['parents'][1]]),
         'revision':dict(a,revision=env['revision'],inputs=[env['revision']]),
         'roi':dict(crop,roi=[2,1,8,8]),'mapping':dict(a,mapping='source.v2'),
         'algorithm':dict(a,algorithm='rgb.v2'),'parameter':dict(a,parameters={'level':2}),
         'original':a,'crop':crop,'attachment':attachment,'ocr':o,'second':b,
         'order_only':dict(pair,parents=pair['parents'][::-1],inputs=pair['inputs'][::-1])}
ids={k:identity(v) for k,v in vectors.items()}
assert len(set(ids.values()))==len(ids)
assert identity(dict(reversed(list(a.items()))))==original
assert counts({original:a,ids['revision']:vectors['revision']},cluster,[])['clusters']==1
assert len(roots({identity(n):n for n in (a,b,pair)}))==2
reject('integer_only',identity,dict(a,pts=5500.0))
reject('schema',identity,{k:v for k,v in a.items() if k!='roi'})
reject('base',identity,dict(a,base='2/2000'))
reject('duplicate_key',lambda:json.loads('{"x":2,"x":3}',object_pairs_hook=unique))
failures=[]
foreign=dict(b,source=digest(b'other-root'))
cross=derive('pair',a,foreign)
assert reject('scope',roots,{**graph,identity(foreign):foreign,identity(cross):cross})=='scope'
for code,n,extra in [('orphan',pair,{}),('cycle',dict(pair,parents=[dict(role='self',node=ids['ordered'])]*2),{}),
                     ('scope',derive('pair',a,vectors['revision']),{ids['revision']:vectors['revision']}),
                     ('inputs',dict(pair,inputs=[src,src]),{identity(b):b})]:
    failures.append(reject(code,roots,{**graph,**extra,ids['ordered']:n}))

# A4 trigger and conflict edges live outside the computation graph.
events=[['subtitle','triggers',original],[original,'challenges','subtitle']]
assert counts(graph,cluster,[original,original])==after
from authority import Gate
gate=Gate('A4')
ticket=gate.ticket('one')
gate.revoke('one')
assert not gate.submit(ticket,b'old')
emit(dict(synthetic=True,ew=W,legacy_hashes=hashes,
          A1=dict(legacy=legacy,raw_rows=[x.decode() for x in rows],projections=projections,before=before,after=after),
          A2=dict(pngs=pngs,vectors=vectors,ids=ids,canonical_original=canonical(a).decode()),
          A3=dict(cross_source="scope",wrong_parent=bad_parent,refusals=refusals,rejected=failures),
          A4=dict(events=events,counts=after,ticket_trace=gate.log,unverified_cluster='UNKNOWN')))
