"""Synthetic-only controls. Faults are applied equally to both disposable test arms."""
from pathlib import Path
import copy
import inspect
import json
import os
import shlex
import shutil
import textwrap

import media
import observe as ob
from adapt import replace
from p10_proto import build, CAP

original_wrappers=ob.wrappers


def fixtures(lab):
    root=lab.root
    old=(root/'key/large.srt').read_text()
    new=root/'key/over.srt'
    new.write_text(old.replace('Moon','Moon '+'u'*600).replace('Pause','Pause '+'w'*600))
    dst=root/'media/over.mkv'
    if not dst.exists():
        media.mux(dst,'-i',root/'media/large.mkv','-i',new,'-map','0:v','-map','0:a','-map','1:s',
                  '-c:v','copy','-c:a','copy','-c:s','srt')
    info=copy.deepcopy(lab.oracle['large'])
    info['seal']['source']=media.sha(dst.read_bytes())
    info['bytes']=dst.stat().st_size
    lab.oracle['over']=info
    shutil.copy(root/'media/text.mkv',root/'key/outside.mkv')
    exports={}
    for name in ('text','large','over','bad','swap'):
        data=media.call('ffmpeg','-v','error','-i',root/'media'/(name+'.mkv'),'-map','0:s:0',
                        '-c:s','srt','-f','srt','-')
        exports[name]=dict(bytes=len(data),sha256=media.sha(data),cues=data.count(b' --> '))
    assert exports['over']['bytes']>CAP
    (lab.out/'exports.json').write_text(json.dumps(exports,indent=2)+'\n')


def fault_wrappers(folder,flag):
    binpath=original_wrappers(folder,flag)
    label=folder.name.rsplit('-',1)[0]
    p=binpath/'ffmpeg'
    script=p.read_text()
    needle='exec '+shlex.quote(shutil.which('ffmpeg'))+' "$@"'
    failure='''
case " $* " in
  *" 0:s:0 "*)
    if [ ! -f "$CDE_LOG/failed-once" ]; then
      touch "$CDE_LOG/failed-once"
      exit 1
    fi;;
esac
'''
    empty='''
case " $* " in
  *" 0:s:0 "*)
    for last do :; done
    : > "$last";;
esac
'''
    if label in ('retry','retry-auto'):
        replace(p,needle,failure+needle)
    if label=='empty':
        replace(p,needle,needle[5:]+empty)
    return binpath


def instrument(out,arm):
    plugin=build(out,arm)
    m=plugin/'mcp_stdio.js'
    m.write_text("import {existsSync} from 'node:fs'\nlet search10=0\n"+m.read_text())
    hook='    const value = await tool.execute(args, exec)'
    replace(m,hook,r'''    const here=process.env.CDE_LOG.split('/').pop().slice(0,-2)
    const count=tool.name==='video_text_search' ? ++search10 : 0
    const shouldCancel=(here==='cancel' && count===1) || (here==='cancel-hit' && count===2)
    const abort=new AbortController()
    const flag=process.env.CDE_LOG+'/pause'
    const timer=shouldCancel?setInterval(()=>{if(existsSync(flag))abort.abort()},5):null
    let value
    try { value=await tool.execute(args,shouldCancel ? {...exec,signal:abort.signal}:exec) }
    finally { if(timer) clearInterval(timer) }''')
    p=plugin/'python/evidence.py'
    hook='    def second(stamp):'
    replace(p,hook,'''    import os, time
    folder = Path(os.environ["CDE_LOG"])
    case = folder.name[:-2]
    if case in ("cancel","cancel-hit") and kind=="subtitle":
        tick = folder/"first"
        if case=="cancel-hit" and not tick.exists():
            tick.touch()
        elif not (folder/"pause").exists():
            (folder/"pause").touch()
            time.sleep(3)
'''+hook)
    return plugin


def extend_lab():
    # Strict one-to-one edits of the Phase 9 harness, not the frozen file.
    body=textwrap.dedent(inspect.getsource(ob.Lab.run))
    body=body.replace("if label=='cancel':", "if label=='legacy-cancel':")

    def change(old,new):
        nonlocal body
        if old.startswith(" "):
            old=textwrap.indent(old,"    ")
            new=textwrap.indent(new,"    ")
        assert body.count(old)==1,old
        body=body.replace(old,new)

    change("start=perf_counter()", """if label=='tiny':
        e['P10_CAP']='64'
    start=perf_counter()""")
    change("            call('video_open',path=str(src),**", """            if label=='denied':
                try:
                    call('video_open',path=str(self.root/'key/outside.mkv'))
                except ValueError as exc:
                    assert 'outside the transport' in str(exc) and not (folder/'counts').exists()
                else:
                    raise AssertionError('directory gate not enforced')
            call('video_open',path=str(src),**""")
    change("            call('observation_goal',goal='Read", """            if label!='no-goal':
                call('observation_goal',goal='Read""")
    change("""            for q in requests:
                call('video_text_search',**q)""","""            for j,q in enumerate(requests):
                if label=='goal' and j==2:
                    call('observation_goal',goal='Check the same source under a fresh observation purpose.')
                if label=='reopen' and j==2:
                    call('video_open',path=str(src))
                if (label=='cancel' and j==0) or (label=='cancel-hit' and j==1):
                    try:
                        call('video_text_search',**q)
                    except ValueError as exc:
                        assert 'cancel' in str(exc).lower()
                        trace[-1]=('cancelled',q,trace[-1][2])
                        assert (folder/'pause').exists() and not list(scratch.rglob('request.sheet'))
                    else:
                        raise AssertionError('missed cancellation')
                blocks=call('video_text_search',**q)
                if label=='denied':
                    val=json.loads(blocks[0]['text'])
                    refs=[val['result_ref'],val['track_ref']]
                    cites=json.loads(call('evidence_reference',ids=refs)[0]['text'])['items']
                    assert [v['allowed_scopes'] for v in cites]==[['subtitle_text'],['stream_metadata']]
                    assert [v['id'] for v in cites]==refs
                    assert all(v['integrity']=='stored_result_hash_verified' for v in cites)
                    detail=json.loads(call('evidence_detail',result_ref=refs[0],path=['items'])[0]['text'])
                    assert detail['source_sha256']==val['source_sha256'] and detail['total']==len(val['items'])""")
    change("            if change:\n                shutil.copy", """            if change:
                oldref=json.loads(blocks[0]['text'])['result_ref']
                shutil.copy""")
    change("                call('video_open',path=str(src))\n                call('video_text_search',**requests[0])\n            if indices:", """                call('video_open',path=str(src))
                try:
                    call('evidence_detail',result_ref=oldref)
                except ValueError as error:
                    assert 'Unknown result_ref' in str(error)
                else:
                    raise AssertionError('old reference crossed source')
                call('video_text_search',**requests[0])
            if indices:""")
    # Preserve the original validator for successful calls; failed receipts
    # are independently required and checked by run.verify.
    check=inspect.getsource(ob.check).replace("and e['tool']=='video_text_search']",
                "and e['tool']=='video_text_search' and e.get('result_ref')]")
    scope=dict(vars(ob),wrappers=fault_wrappers,build=instrument)
    exec(check+'\n'+body,scope)
    ob.Lab.run=scope['run']


def diagnostics(lab,one,pair):
    fixtures(lab)
    extend_lab()
    q=ob.queries(16)
    auto=lambda x:dict(x,channel='auto')
    entries=[
        ('bad','bad',q[:3],(3,1)),
        ('empty','text',[q[0],auto(q[0]),q[1]],(3,3)),
        ('retry','text',q[:3],(3,2)),
        ('retry-auto','text',[auto(q[0])]*3,(3,2)),
        ('auto','text',[auto(q[9]),auto(q[5]),auto(q[0]),dict(q[1],channel='asr'),auto(q[9])],(4,1)),
        ('absent','short',[q[0],auto(q[0]),q[1]],(0,0)),
        ('goal','text',q[:4],(4,2)),
        ('no-goal','text',q[:2],(2,2)),
        ('reopen','text',q[:4],(4,2)),
        ('revision','text',q[:1],(2,2)),
        ('denied','text',q[:2],(2,1)),
        ('cancel','text',q[:2],(3,2)),
        ('cancel-hit','text',q[:3],(4,2)),
        ('tiny','text',q[:3],(3,3)),
        ('over','over',[dict(q[0],end=.2)]*2,(2,2)),
        ('long','large',q[:8],(8,1)),
    ]
    for i,(name,fixture,req,expected) in enumerate(entries):
        if os.environ.get('P10_ONLY') and name not in os.environ['P10_ONLY'].split(','):
            continue
        a,b=pair(lab,name,'AB' if i%2==0 else 'BA',fixture,req,
                 [1,3,5,7] if name in ('long','denied','goal','cancel','cancel-hit','bad','retry') else (),name=='revision')
        assert (a['extract'],b['extract'])==expected,(name,a['extract'],b['extract'])
        ledger=b['ledger']
        if name in ('tiny','empty','over','no-goal','absent'):
            assert b['held']==b['hits']==0
        if name=='auto':
            assert ledger[0][:3]==ledger[4][:3]==['dependency_missing','asr','completed']
            assert ledger[1][:4]==['completed','subtitle',None,0] and ledger[2][3]>0
            assert ledger[3][:3]==['dependency_missing','asr',None] and b['audioprobes']==3
        if name.startswith('retry'):
            assert ledger[1][3]>0 and ledger[2][3]>0
            if name=='retry':
                assert ledger[0][:2]==['unsupported','subtitle']
            else:
                assert ledger[0][:3]==['dependency_missing','asr','unsupported']
        if name=='empty':
            assert ledger[0][3]==0 and ledger[1][:3]==['dependency_missing','asr','completed']
        if name=='bad':
            for arm in ('A','B'):
                raw=json.loads((lab.out/(name+'-'+arm)/'raw.json').read_text())
                for op,_,blocks in raw:
                    if op=='video_text_search':
                        cues=json.loads(blocks[0]['text'])['unfiltered_items']
                        assert all(c['end_seconds']>c['start_seconds'] for c in cues)
                        assert 'zero' not in [c['text'] for c in cues]
        print('case PASS:',name,flush=True)
