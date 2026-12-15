// Bounded to a single authorized call. The independent pass has no input PNG argument.
import { readdir } from 'node:fs/promises'
import { join } from 'node:path'
import { emit } from './transfer.mjs'

export async function acquire(indices,timeline,binding,config,signal,nativeBatch,assertSource) {
  const groups=[]
  for (const i of [...new Set(indices)].sort((a,b)=>a-b)) {
    const prev=groups.at(-1)
    if (!prev || (process.env.CDE_ARM!=='batch' &&
        timeline[i].seconds-timeline[prev.at(-1)].seconds>6)) groups.push([i])
    else prev.push(i)
  }
  emit({windows:groups.map(g=>g.length)})
  for (const g of groups) {
    if (g.length<2) continue
    signal?.throwIfAborted()
    try {
      await nativeBatch(binding,config,g.map(source_frame=>({source_frame})),signal,true)
    } catch {
      signal?.throwIfAborted()
      await assertSource(binding)
      emit({fallback:'single-delivery'})
      return
    }
  }
}

export async function verifyBatch(binding,indices,dir,signal,run,config,assertSource) {
  const sorted=[...new Set(indices)].sort((a,b)=>a-b)
  const select=sorted.map(i=>'eq(n\\,'+i+')').join('+')
  signal?.throwIfAborted()
  try {
    await run(config.ffmpegPath || 'ffmpeg', ['-v','error','-xerror','-noautorotate',
      '-i',binding.manifest.video_path,'-map','0:v:0','-vf','select='+select+',format=rgb24',
      '-fps_mode','passthrough','-start_number','0','-frames:v',String(sorted.length),
      join(dir,'proof-%d.png')],signal,dir)
    signal?.throwIfAborted()
    await assertSource(binding)
    const files=await readdir(dir)
    if (process.env.CDE_DROP==='proof' || files.length!==sorted.length ||
        sorted.some((x,i)=>!files.includes('proof-'+i+'.png'))) throw new Error('incomplete batch')
    return new Map(sorted.map((idx,i)=>[idx,join(dir,'proof-'+i+'.png')]))
  } catch {
    signal?.throwIfAborted()
    await assertSource(binding)
    emit({fallback:'single-verify'})
    return new Map()
  }
}

// Synthetic host only. Normal calls retain the exact execution object.
let testController, used=false
export function execution(exec,name) {
  if (used || process.env.CDE_CANCEL!==name) return exec
  used=true
  testController=new AbortController()
  return {...exec,signal:testController.signal}
}
export function launched(child,argv,signal) {
  if (testController && signal===testController.signal && argv.includes('-frames:v')) {
    child.once('spawn',()=>setTimeout(()=>testController.abort(new Error('cancelled')),15))
  }
}
