// Imported only by a disposable copy of the pinned source.
import { appendFileSync } from 'node:fs'
import { createHash } from 'node:crypto'

export const emit = obj => appendFileSync(process.env.CDE_EVENTS, JSON.stringify(obj)+'\n')
const hash = x => createHash('sha256').update(x).digest('hex')
const mode = process.env.CDE_ARM
export function captureClock(stderr) {
  const line = stderr.split('\n').find(x=>x.startsWith('CDE_CLOCK '))
  return line && JSON.parse(line.slice(10))
}

export function propagate(binding) {
  const m = binding.manifest, proof = binding.cdeClock
  delete binding.cdeClock
  if (!proof) return
  const start = performance.now()
  let status = 'invalid'
  try {
    // The independent mux receipt contains a count and digest, never lookup coordinates.
    const seal = JSON.parse(process.env.CDE_SEAL)
    if (mode==='truncate') proof.body = JSON.stringify(JSON.parse(proof.body).slice(0,-1))
    if (mode==='stale') proof.source = 'old-revision'
    if (proof.source !== m.video_sha256 || proof.source !== seal.source ||
        proof.segment !== 0 || proof.stream !== seal.stream || proof.base !== seal.base ||
        proof.base !== m.time_base || proof.count !== m.source_frame_count ||
        proof.count !== seal.count || proof.count>8192 ||
        proof.body.length > (mode==='limit'?16:524288) ||
        hash(proof.body)!==proof.digest || proof.digest!==seal.digest) return
    const rows = JSON.parse(proof.body)
    if (!rows.length || rows.length!==proof.count || rows.some(([p,s,d],i)=>
      !Number.isSafeInteger(p) || !Number.isFinite(Number(s)) || (i && p<=rows[i-1][0]) ||
      (d!==null && !Number.isSafeInteger(d)))) return
    status = 'propagated'
    return rows.map(([pts,s],index)=>({index, pts, seconds:Number(s)}))
  } finally {
    emit({clock:status, bytes:Buffer.byteLength(JSON.stringify(proof)), missing:proof.missing,
          producer_ms:proof.producer_ms, validation_ms:performance.now()-start})
  }
}

const sheets = new WeakMap()
const parser = 'rc5-srt-strict/1'
function parse(sheet) {
  const stamp = x => {
    const [h,m,s] = x.split(':')
    return sheet.source_time_offset + 3600*Number(h) + 60*Number(m) + Number(s.replace(',','.'))
  }
  // Only canonical, numbered FFmpeg SRT exports. Anything else delegates.
  const chunks = sheet.srt.split(/\n\n/).filter(Boolean)
  return chunks.map((part,i)=>{
    const cue = /^(\d+)\n(\d+:\d+:\d+[,\.]\d+) --> (\d+:\d+:\d+[,\.]\d+)\n([\s\S]+)$/.exec(part)
    if (!cue || Number(cue[1])!==i+1) throw new Error('noncanonical')
    const lo = stamp(cue[2]), hi = stamp(cue[3])
    if (!(hi>lo)) throw new Error('bad duration')
    return {start_seconds:lo,end_seconds:hi,text:cue[4].trim()}
  })
}

export async function textQuery(b, args, run, signal) {
  if (args.channel==='asr' || !b.taskId) return run(args)
  signal?.throwIfAborted()
  const start = performance.now()
  const key = JSON.stringify([b.manifest.video_sha256,b.taskId,args.source,'s:0',args.ffmpeg,
    args.ffprobe,process.env.CDE_EXTRACTOR,parser])
  let entry = sheets.get(b)
  const invalidate = !!entry && entry.key!==key
  if (invalidate) { sheets.delete(b); entry = null }
  const hit = !!entry
  const validation_ms = performance.now()-start
  if (!entry) {
    const sheet = await run({...args,channel:'subtitle',export9:true})
    if (typeof sheet.srt!=='string' || !Number.isSafeInteger(sheet.stream?.index) ||
        !sheet.srt || Buffer.byteLength(sheet.srt)>1024*1024) {
      emit({fallback:'no-share',validation_ms})
      if (sheet.srt===undefined && args.channel==='subtitle') return sheet
      if (sheet.srt===undefined && args.channel==='auto')
        return {...await run({...args,channel:'asr'}),subtitle_status:sheet.status}
      return run(args)
    }
    entry = {key, sheet}
  }
  signal?.throwIfAborted()
  const t = performance.now()
  const parsed = !entry.rows
  let rows
  try { rows = entry.rows ?? parse(entry.sheet) }
  catch {
    sheets.delete(b)
    emit({fallback:'parse',parse_ms:performance.now()-t,validation_ms})
    return run(args)
  }
  const parse_ms = performance.now()-t
  if (mode!=='export') entry.rows=rows
  if (!hit) {
    // Bound serialized live data. Do not keep the SRT after materializing entries.
    if (entry.rows) delete entry.sheet.srt
    entry.size=Buffer.byteLength(JSON.stringify(entry))
    if (entry.size<=1048576) sheets.set(b,entry)
  }
  const f=performance.now()
  const items=rows.filter(x=>x.start_seconds<args.end && x.end_seconds>args.start)
  emit({hit,parsed,invalidate,bytes:entry.size,validation_ms,parse_ms,filter_ms:performance.now()-f})
  if (args.channel==='auto' && !items.length)
    return {...await run({...args,channel:'asr'}),subtitle_status:'completed'}
  return {status:'completed',channel:'subtitle',stream:entry.sheet.stream,items,
    source_time_offset:entry.sheet.source_time_offset,model_sha256:null,
    scope:'Timestamped text track excerpts. ASR times are estimated, and neither track is visual evidence.'}
}
