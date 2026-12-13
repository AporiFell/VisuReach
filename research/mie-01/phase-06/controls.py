"""Untimed controls. Only the generated fixture is offered, never a network resource."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from run import Product, LOCK, HERE, build, put, get, evidence, check


def test(root, python, host):
    media=root/'media'
    source=media/'clock.mkv'
    cfg=host/'config.json'
    cfg.write_text(json.dumps(dict(pythonPath=str(python),ffmpegPath='/usr/bin/ffmpeg',
                       evidenweftPath=str(root/'ew'),cacheDir=str(host/'cache'),
                       compactEvidence=False,allowDownloads=False)))
    argv=['node',root/'package/mcp_stdio.js',cfg]
    env=dict(PATH=os.environ['PATH'],HOME=str(host),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1')
    no_root=subprocess.run(argv,cwd=host,env=env,input=b'',capture_output=True,timeout=15)
    assert no_root.returncode!=0 and b'authorized source directories' in no_root.stderr
    result={'no_authorized_roots_exit':no_root.returncode}
    with subprocess.Popen(argv+[media],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          cwd=host,env=env,stderr=subprocess.DEVNULL,bufsize=0) as p:
        cl=Product(p)
        cl.rpc('initialize',capabilities={},protocolVersion='2025-11-25',
               clientInfo=dict(name='mie06',version='1'))
        cl.call('video_open',path=str(source))
        def strict(pts):
            response=cl.rpc('tools/call',name='delivery_request',
                            arguments=dict(pts=[pts],reason='Verify the exact synthetic clock sample.'))
            assert not any(b['type']=='image' for b in response['content'])
            return response
        no_goal=strict(5500)
        assert no_goal['isError'] and 'observation_goal' in no_goal['content'][0]['text']
        result['goal_required_no_image']=True
        cl.call('observation_goal',goal='Check the two original timestamps and leave gaps unknown.')
        gap=strict(5600)
        result['non_frame_5600_no_image']=True
        result['non_frame_isError']=gap.get('isError',False)
        sub=json.loads(cl.call('video_text_search',channel='subtitle',query='ABSENT',
                               start=5.375,end=6.125)[0]['text'])
        assert sub['channel']=='subtitle' and sub['total']==0 and sub['unfiltered_items'][0]['text']=='ALPHA'
        result['valid_subtitle_no_match']=dict(total=sub['total'],channel=sub['channel'],
                                                available=sub['unfiltered_items'][0]['text'])
        p.stdin.close()
        assert p.wait(timeout=10)==0
    for arm in ['off','coarse','fine']:
        folder=host/arm
        folder.mkdir()
        with subprocess.Popen([sys.executable,'-B',HERE/'adapter.py',source,folder,arm,'2097152'],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0) as p:
            q=dict(id=0,label='A',session='controls',epoch=1,parser=1,context=0,authorized=True)
            def issue():
                put(p,q)
                assert get(p)==evidence(LOCK['items']['A'])
                r=check(get(p),q)
                assert not any(o['hit'] for o in r['ops'])
                return r['parents']
            parents=issue()
            denied=[]
            for patch,reason in [({'authorized':False},'denied'),({'cancelled':True},'cancelled'),
                                 ({'label':'unknown'},'unknown')]:
                put(p,{**q,**patch})
                assert get(p)==dict(status=reason,ops=[])
                denied.append(reason)
            q.update(epoch=2,id=1)
            newer=issue()
            assert all(newer[k]!=v for k,v in parents.items())
            result[arm]=dict(no_delivery=denied,new_epoch_cold=True)
            p.stdin.close()
            assert p.wait(timeout=10)==0
    return result


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    archive,ew,python=map(lambda s:Path(s).absolute(),sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'inputs'
        assert build(root,archive,ew)==LOCK
        print(json.dumps(test(root,python,Path(tmp)),indent=2))
