"""Paired adversarial real-video control: decoder emits target's actual neighbor.
Leave the exact validator, delivery fallback and independent proof untouched.
"""
from pathlib import Path
import argparse
import json
import sys

import inspect_live as live
from paired import submit
from seek.bench import oracle

HERE=Path(__file__).resolve().parent

def child(packet):
    bad=packet.pop('neighbor')
    stage=live.STAGE
    def inject(folder,lazy):
        plugin=stage(folder,lazy)
        index=plugin/'index.js'
        code=index.read_text()
        point='const select = pts.map('
        check='if (base !== binding.manifest.time_base'
        if bad:
            code=live.replace(code,point,'const select = indices.map(i=>timeline[i+1].pts).map(')
        code=live.replace(code,check,"""appendFileSync(join(HERE,'spawns'),'compare:'+JSON.stringify({pts,received,base})+'\\n')
    """+check)
        index.write_text(code)
        return plugin
    live.STAGE=inject
    packet['path']=Path(packet['path'])
    x=live.worker(**packet)
    cmp,=[json.loads(e[8:]) for e in x['events'] if e.startswith('compare:')]
    assert len(cmp['pts'])==len(cmp['received'])==1
    assert cmp['pts']==[x['images'][0]['pts']] and cmp['base']==x['images'][0]['time_base']
    assert (cmp['pts']!=cmp['received'])==bad
    assert x['events'].count('seek_attempt')==1 and x['events'].count('seek_accepted')==int(not bad)
    assert len(x['delivery'])==1+int(bad) and len(x['verification'])==1
    return x|{'neighbor_fault':bad, 'received_before_fallback':cmp['received'][0]}

if __name__=='__main__':
    if '--child' in sys.argv:
        print(json.dumps(child(json.load(sys.stdin)))); raise SystemExit(0)
    p=argparse.ArgumentParser();p.add_argument('--video',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--sha',required=True)
    p.add_argument('--ordinal',type=int,default=1363);a=p.parse_args()
    # Use the same measurement wrapper; only child entry differs.
    import paired
    old=paired.subprocess.Popen
    def substitute(cmd,**kw):
        if Path(cmd[-1]).name=='inspect_live.py':
            cmd=[*cmd[:-1],str(HERE/'neighbor.py'),'--child']
        return old(cmd,**kw)
    paired.subprocess.Popen=substitute
    rows=[]
    try:
        for rep,order in enumerate(([False,True],[True,False])):
            for bad in order:
                job=dict(path=str(a.video.resolve()),pin=a.sha,arm='key',proof='stock',
                         ids=[a.ordinal],fault=None,neighbor=bad)
                row=submit(job,80)|dict(repeat=rep)
                assert 'failure' not in row
                rows.append(row)
    finally:
        paired.subprocess.Popen=old
    assert len({r['output_sha'] for r in rows})==1
    stream=oracle(a.video,[a.ordinal],rows)
    a.out.write_text(json.dumps(dict(rows=rows,ids=[a.ordinal],stream=stream,external_oracle=True),indent=2)+'\n')
