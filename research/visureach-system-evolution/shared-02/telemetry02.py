"""Symmetric host/JS subprocess audit. No detailed stdout, paths or images retained."""
from contextlib import contextmanager
from pathlib import Path
import json, subprocess,time
from unittest.mock import patch

from adaptive import insert_once
from seek import route

def since(t):return time.monotonic()-t

@contextmanager
def timeline(events):
    init,wait=subprocess.Popen.__init__,subprocess.Popen.wait
    prepare=route.stage
    tool=route.Demand._tool
    exit_=route.Demand.__exit__
    def popen(self,args,*a,**kw):
        begin=time.monotonic()
        result=init(self,args,*a,**kw)
        if isinstance(args,(list,tuple)):
            kind=Path(args[0]).name
            if kind in ('ffprobe','ffmpeg','node'):
                self.shared02_event=(kind,begin,since(begin), '-show_frames' in args)
        return result
    def waited(self,*a,**kw):
        result=wait(self,*a,**kw)
        q=getattr(self,'shared02_event',None)
        if q is not None:
            self.shared02_event=None
            kind,t,spawn,clock=q
            events.append(dict(kind='py_'+kind,wall=since(t),spawn=spawn,full_clock=clock,code=result))
        return result
    def call(self,name,**arguments):
        t=time.monotonic()
        try:return tool(self,name,**arguments)
        finally:events.append(dict(kind='rpc_'+name,wall=since(t)))
    def stage(folder,lazy):
        t=time.monotonic()
        p=prepare(folder,lazy)
        q=p/'index.js';s=q.read_text()
        s=insert_once(s,"async function sha256File(path) {",r"""function s2record(kind, begin, detail={}) {
  appendFileSync(join(HERE,'s2-native.jsonl'), JSON.stringify({kind,wall:Number(process.hrtime.bigint()-begin)/1e9,...detail})+'\n')
}
async function sha256File(path) {
  const s2At = process.hrtime.bigint()""")
        s=insert_once(s,"  return hash.digest('hex')","  s2record('node_identity',s2At)\n  return hash.digest('hex')")
        s=insert_once(s,"    const child = spawn(command, argv, {","""    const s2At = process.hrtime.bigint()
    const child = spawn(command, argv, {""")
        s=insert_once(s,"resolvePromise({ stdout, stderr })","""      s2record(argv.includes('-show_entries') ? 'node_ffprobe' : argv.includes('-vf') ? 'node_decode' : 'node_child',
               s2At,{stdout_bytes:Buffer.byteLength(stdout),seek:argv.includes('-ss')})
      resolvePromise({ stdout, stderr })""")
        q.write_text(s)
        events.append(dict(kind='stage_native_plugin',wall=since(t)))
        return p
    def finish(host,*a):
        if host._folder:
            p=Path(host._folder.name)/'plugin'/'s2-native.jsonl'
            if p.exists():
                for line in p.read_text().splitlines():events.append(json.loads(line))
        ret=exit_(host,*a)
        events.append(dict(kind='node_delivery_trace',starts=host.stats()['starts'],
                           decoded=host.stats()['decoded']))
        return ret
    with patch.object(route,'stage',stage), patch.object(route.Demand,'_tool',call),patch.object(route.Demand,'__exit__',finish),          patch.object(subprocess.Popen,'__init__',popen),patch.object(subprocess.Popen,'wait',waited):
        yield
