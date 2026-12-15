// Local test adapter. One owner, fresh temporary directories, actual installed apply and tools.
// The adapter itself provides attachment storage and a declared image-capable route. No model.
import {createHash, randomUUID} from 'node:crypto'
import {readFile, readdir, stat} from 'node:fs/promises'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {setTimeout as delay} from 'node:timers/promises'

const [mode, cfg, source, ...plugins] = process.argv.slice(2)
const config = JSON.parse(await readFile(cfg))
const sha = bytes => createHash('sha256').update(bytes).digest('hex')
const agent = {id:'local-' + randomUUID(), session:{requestHeader: () =>
  ({config:{provider:'local', model:'image-client'}})}}
const attachments = new Map()
const entries = () => readdir(config.cacheDir, {recursive:true})
function mount(plugin) {
  const tools = new Map()
  const ctx = {effect: run => run(), tools:{register: t => tools.set(t.name, t)}, get(name) {
    if (name === 'llm') return {resolveModelInfo: async () => ({inputModalities:['image']})}
    if (name === 'attachments') return {saveImage: async ({data, mediaType, name}) => {
      const attachmentId = 'sha256:' + sha(data)
      attachments.set(attachmentId, data)
      return {attachmentId, mediaType, width:data.readUInt32BE(16), height:data.readUInt32BE(20),
              name, bytes:data.length}
    }}
  }}
  return import(pathToFileURL(join(plugin, 'index.js'))).then(({apply}) => {
    apply(ctx, config)
    return (name, args, signal) => tools.get(name).execute(args, {agent, signal})
  })
}

async function recover() {
  const call = await mount(plugins[0])
  const open = signal => call('video_open', {path:source}, signal)
  const control = new AbortController()
  let settled = false
  const start = performance.now()
  const first = open(control.signal).then(() => 'opened', e =>
    /cancelled/i.test(e.message) || e.name === 'AbortError' ? 'cancelled' : 'other_error')
    .finally(() => { settled = true })
  while (!settled) {
    await delay(5)
    if ((await entries()).some(p => p.endsWith('/window-0.json'))) {
      control.abort()
      break
    }
  }
  const status = await first
  const after = await entries()
  const bytes = async paths => (await Promise.all(paths.map(async p => {
    const info = await stat(join(config.cacheDir,p))
    return info.isFile() ? info.size : 0
  }))).reduce((a,b) => a+b, 0)
  const stagedBytes = await bytes(after)
  const resume = performance.now()
  const retry = await open()
  const again = performance.now()
  const warm = await open()
  const end = performance.now()
  const done = await entries()
  const manifest = JSON.parse(await readFile(join(config.cacheDir,done.find(p => p.endsWith('/manifest.json')))))
  return {status, aborted:control.signal.aborted, stagedBytes,
    windows:after.filter(p => /window-\d+\.json$/.test(p)).length,
    published:after.filter(p => p.endsWith('/manifest.json')).length,
    ledgers:after.filter(p => p.startsWith('active-journal-v3/')).length,
    stagesLeft:done.filter(p => p.endsWith('-checkpoint')).length, retry, warm,
    reused:manifest.window_receipts_reused, total:manifest.analysis_windows,
    times:[resume-start,again-resume,end-again].map(Math.round)}
}

async function migrate() {
  const rows = []
  for (const plugin of plugins) {
    const call = await mount(plugin)
    const open = await call('video_open', {path:source})
    const previous = (await call('observation_record', {action:'list'})).items
    const proofs = []
    for (const item of previous) {
      proofs.push(await call('claim_verify', {revision_id:item.revision_id}))
    }
    await call('observation_goal', {goal:'Check marker geometry at a known source tick'})
    const delivery = await call('delivery_request', {pts:[3050],reason:'Inspect the native marker region'})
    const id = delivery.envelope.match(/evidence_id=(\S+)/)[1]
    const data = attachments.get(delivery.images[0].attachmentId)
    const saved = await call('observation_record',{action:'create', kind:'direct',
      claim_scope:'visual', content:'A rectangle is visible in the frame.', evidence_ids:[id]})
    const checked = await call('claim_verify', {revision_id:saved.revision_id})
    const file = (await entries()).find(p => p.endsWith('/native/frame_1.png'))
    const info = await stat(join(config.cacheDir,file), {bigint:true})
    rows.push({open, previous, proofs, id, image:data.toString('base64'), saved, checked,
      native:[String(info.ino), String(info.mtimeNs), sha(await readFile(join(config.cacheDir,file)))]})
  }
  return rows
}
console.log(JSON.stringify(mode === 'cancel' ? await recover() : await migrate()))
