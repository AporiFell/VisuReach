"""Actual stdio sidecar -> native Node tool chain regression; no image data published."""
from io import BytesIO
from hashlib import sha256
from pathlib import Path
import base64,json,os,subprocess,sys
from PIL import Image

HERE=Path(__file__).resolve().parent
def check(media,case,pl=None):
    cmd=[sys.executable,'-B',str(HERE/'mcp02.py'),str(media),case]
    if pl:cmd+=['--prediloom',str(pl)]
    p=subprocess.Popen(cmd,
             stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    seq=0
    def call(method,params={},error=False):
        nonlocal seq
        seq+=1
        p.stdin.write(json.dumps(dict(jsonrpc='2.0',id=seq,method=method,params=params))+'\n')
        p.stdin.flush()
        r=json.loads(p.stdout.readline());assert r['id']==seq
        if error:
            assert 'error' in r;return
        assert 'result'in r,r
        return r['result']
    def tool(name, error=False, **args):return call('tools/call',dict(name=name,arguments=args),error=error)
    try:
        call('initialize')
        listed={q['name']for q in call('tools/list')['tools']}
        pl_result=json.loads(tool('retrieve',form={'questions':[]})['content'][0]['text'])
        assert pl_result['status']==('UNKNOWN' if pl else 'DISABLED') and pl_result['evidence']=='NOT_OBSERVED'
        if pl:assert pl_result['catalog_pin'] and len(pl_result['matches'])>0 and not pl_result['candidates']
        s=json.loads(tool('source_info')['content'][0]['text'])
        def addr(i):
            # Use known frozen metadata PTS from the selected source, not
            # approximate time conversions for noncanonical VFR files.
            return i*1001 if case=='381' else i*512
        v=json.loads(tool('observe',operation='R0',lo=addr(60),hi=addr(72),limit=1)['content'][0]['text'])
        assert v['status']=='COMPUTED' and v['evidence']=='NOT_OBSERVED'
        c=tool('delivery_request',pts=[addr(60),addr(72)])['content']
        assert len(c)==3
        import re
        ids=re.findall(r'evidence_id=(\S+)',c[0]['text']);assert len(ids)==2
        hashes=[]
        for j in (1,2):
            a=base64.b64decode(c[j]['data'],validate=True)
            with Image.open(BytesIO(a))as im:hashes.append(sha256(im.convert('RGB').tobytes()).hexdigest())
        q=json.loads(tool('claim_verify',evidence_ids=ids)['content'][0]['text'])
        assert q['source_integrity']=='verified' and len(q['items'])==2
        ak=dict(sha256=s['sha256'],stream=0,time_base=list(map(int,s['base'].split('/'))),
                span=[addr(60),addr(73)],queries=[dict(id='A',object='O',hypothesis='H',text='Visible motion')],
                budget=dict(broad=4,local=1,radius_pts=addr(8),per_query=2,pairs=5),low_below=0)
        a=json.loads(tool('locate',request=ak)['content'][0]['text'])
        assert a['status']=='disabled' and a['proposal_only'] and a['evidence']=='NOT_OBSERVED' and not a['candidates']
        tool('claim_verify',error=True,evidence_ids=['nonexistent'])
        p.stdin.close();assert p.wait()==0
        return dict(case=case,result='complete',listed=sorted(listed),images=2,verified=2,
                    analyzed=True,advisory_before_media=True,foreign_evidence_rejected=True,prediloom='offline_advisory' if pl else 'disabled',
                    aks_l='bound_without_scorer',digest=sha256(''.join(hashes).encode()).hexdigest())
    finally:
        if p.poll() is None:p.terminate();p.wait()

if __name__=='__main__':print(json.dumps(check(Path(sys.argv[1]),sys.argv[2],sys.argv[3] if len(sys.argv)>3 else None),indent=2))
