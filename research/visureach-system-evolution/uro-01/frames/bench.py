"""Run cold workers for real Q6 requests; exit nonzero on any drift."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from hashlib import sha256

from traversal import Traversal, Checkpoint, Q6, HERE, require, source_digest
from checkpoint import Limits
from test_checkpoint import moving, ask, STOP, LOOK, REF
sys.path.insert(0,str(Q6.parent/'aks-l-qcsf5'/'bench'))
from inputs_q5 import prepare
from process_meter import launch, wire

FILES = {'full':['catalog.json','receipt.json','wave.json'],
         'dacf':['scan.json','gap.json'],
         'relations':['relations-receipt.json','routes.json','measurements.json.gz']}


def run(p):
    path = Path(p['path'])
    names = ('full','dacf','relations') if p['joint'] else ('dacf',)
    grant = dict(source=p['source'], scope='whole:stream0:v1', task_id='uro-01')
    batch = dict(calls=[ask(name,2)['calls'][0] for name in names])
    actions = [batch]
    if p['joint']:
        actions += [LOOK,dict(disclose=dict(images=[REF]))]
    with Checkpoint(path,grant,allowed_root=path.parent,enable=names,
                    ew_root=os.environ['Q5_EW'],observer=p['joint']) as cp:
        shared = Traversal(cp,p['mode'],p['cap'])
        result = shared.run(actions+[STOP], limits=Limits(context_images=1,context_bytes=1<<20))
        history = result['view']['history']
        require(all(not h['error'] for h in history) and len(history)==len(names)
                and result['reason']==STOP['reason'], str(result['decisions']))
        costs = cp.stats()
        rows = [h['result'] for h in history]
        r = dict(mode=p['mode'],joint=p['joint'],cap=p['cap'],source=p['source'],
                 paths=dict(shared.counts),work=costs['extensions'],mcp=costs['mcp'])
        hashes = {k:h.hexdigest() for k,h in shared.hashes.items()}
        checks = dict(source=p['source'],pixels=hashes,
                      replies=sha256(wire(rows)).hexdigest(),status=result['status'])
        for i,name in enumerate(names,1):
            for fname in FILES[name]:
                raw = cp.artifact('c'+str(i),fname)
                doc = json.loads(gzip.decompress(raw) if fname.endswith('.gz') else raw)
                if fname in ('scan.json','receipt.json'):
                    del doc['seconds']
                normalized = wire(doc).replace(str(cp.measures.folder).encode(), b'<task>').replace(
                    str(path.parent).encode(), b'<source>')
                checks[fname] = sha256(normalized).hexdigest()
        if p['joint']:
            proof, = history[0]['receipts']
            require(proof['reference'] and proof['sha256_rgb']==p['oracle'] and proof['pts']==0
                    and proof['ordinal']==proof['stream']==0 and proof['source']==p['source']
                    and proof['semantic_support']=='requires_independent_review'
                    and result['budgets']['context']['images']==1, 'original')
            checks['verified'] = {k:v for k,v in proof.items() if k!='reference'}
            require(rows[1]['plan']['advisory_only'] and not rows[1]['candidates']
                    and not rows[2]['candidates'], 'candidate conflation')
            for lane in ('bgr','gray'):
                require(hashes['dacf_'+lane] == hashes['relations_'+lane], 'shared raster drift')
            r['channels'] = rows[2]['receipt']
        n = p['n']
        require(shared.counts['index_bgr']==shared.counts['dacf_bgr']==n
                and costs['extensions']['dacf_edges']==n-1, 'partial support')
        if p['joint']:
            require(r['channels']['raster_count']==n==shared.counts['relations_bgr'], 'relations')
        r['check'] = checks
        return r


def fixtures(root):
    video = moving(root/'motion.mkv')
    def oracle(path):
        return sha256(subprocess.check_output(['ffmpeg','-v','error','-i',path,
                '-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'])).hexdigest()
    yield 'motion',video,17,oracle(video)
    short, info = prepare('short',root)
    yield 'short',short,60,info['first_sha256_rgb']
    edge = root/'boundary.mkv'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i',
                    'testsrc2=size=192x108:rate=2:duration=33','-vf',
                    "select='not(eq(n,12)+eq(n,30)+eq(n,59))'",'-fps_mode','passthrough',
                    '-c:v','ffv1','-threads','1','-fflags','+bitexact',edge],check=True)
    yield 'boundary',edge,63,oracle(edge)


def main():
    rows, expected = [], {}
    with tempfile.TemporaryDirectory() as folder:
        for key,video,n,oracle in fixtures(Path(folder)):
            cases = [(True,mode,64<<20) for mode in ('stock','share','split')]
            if key == 'motion':
                cases += [(False,mode,64<<20) for mode in ('stock','split')] + [(True,'split',1)]
            if key == 'short':
                cases += list(reversed(cases))
            for joint,mode,cap in cases:
                p = dict(path=str(video),mode=mode,cap=cap,source=source_digest(video),
                         n=n,oracle=oracle,joint=joint)
                row = launch(HERE/'bench.py', p)
                print(key,joint,mode,cap,row['cost']['wall_ns']/1e9,row['paths'], file=sys.stderr,flush=True)
                if joint:
                    e = row['channels']['evolution_records']
                    if key in ('motion','short'):
                        require(e==(28 if key=='motion' else 0),'lost evolution control')
                    if key=='boundary':
                        require(row['work']['full_windows']==2, 'lost window')
                target = expected.setdefault((key,joint),row['check'])
                require(target==row['check'], 'drift: '+str([k for k in target if target[k]!=row['check'][k]]))
                active = joint and mode!='stock' and cap>1
                decoders = (1 if mode=='split' else 2) if active else (3 if joint else 2)
                require(row['paths']['analysis_decoders']==decoders,'wrong analysis passes')
                require(row['paths'].get('bgr_reused',0)==(n if active else 0),'wrong BGR reuse')
                require(row['paths'].get('gray_reused',0)==(n if active else 0),'wrong gray reuse')
                row['case'] = key
                row['equivalent'] = True
                if mode!='stock' or any(r['case']==key and r['joint']==joint for r in rows):
                    row['check'] = sha256(wire(target)).hexdigest()
                rows.append(row)
    print(json.dumps(rows,indent=2,sort_keys=True))


if __name__=='__main__':
    if '--suite' in sys.argv:
        main()
    else:
        print(json.dumps(run(json.load(sys.stdin))))
