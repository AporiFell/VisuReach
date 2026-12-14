"""Splice research-only internal edges into a fresh rc.5 export."""
from pathlib import Path
import shutil


def patch(plugin, replace):
    index = plugin/'index.js'
    ext = plugin/'integration.js'
    host = plugin/'mcp_stdio.js'
    shutil.copy(Path(__file__).with_name('windows.mjs'),plugin)
    index.write_text("import { acquire, verifyBatch, launched } from './windows.mjs'\n"+index.read_text())
    replace(index,"    const onAbort = () => child.kill()",
            "    const onAbort = () => child.kill()\n    launched(child,argv,signal)")
    replace(index,'      let decodedBatch = null','''      let decodedBatch = null
      if (ptsList.length>1 && ptsList.length<=8 && config.batchSourceDecode!==false) {
        const targets = [...wanted.map(w=>w.source_frame), ...offIndex.map(e=>e.index)]
        await acquire(targets,timeline,binding,config,exec.signal,nativeBatch,assertSource)
      }''')
    replace(index,'    async worker(operation, request, signal) {','''    verifyGroup: (b,indices,dir,signal) =>
      verifyBatch(b,indices,dir,signal,run,config,assertSource),
    async worker(operation, request, signal) {''')
    replace(ext,'        const checkedOriginals = new Map()', '''        const checkedOriginals = new Map()
        let group = new Map()
        if (ids.length>1 && ids.length<=8 && ids.every(id=>evidence.has(id))) {
          const indices = []
          for (const id of ids) indices.push((await exact(b,exec,evidence.get(id).pts)).source_frame)
          group = await backend.verifyGroup(b,indices,temp,exec.signal)
        }''')
    replace(ext,'          await backend.decode(b, frame.source_frame, out, exec.signal)\n          const bytes = await readFile(out)',
            '''          if (!group.has(frame.source_frame)) await backend.decode(b, frame.source_frame, out, exec.signal)
          const bytes = await readFile(group.get(frame.source_frame) ?? out)''')
    host.write_text("import { execution } from './windows.mjs'\n"+host.read_text())
    replace(host,'await tool.execute(args, exec)','await tool.execute(args, execution(exec,tool.name))')
