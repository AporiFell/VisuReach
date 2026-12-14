// A thin test host using the production apply -> video_open -> execute(signal) path.
// All inputs are supplied by audit.py in a new temporary lab. No download or stubbed decoder.
import assert from 'node:assert/strict'
import {readFile, readdir} from 'node:fs/promises'
import {join, sep} from 'node:path'
import {pathToFileURL} from 'node:url'
import {setTimeout as pause} from 'node:timers/promises'

const [configFile, plugin, media, hash, action] = process.argv.slice(2)
const config = JSON.parse(await readFile(configFile, 'utf8'))
const {apply} = await import(pathToFileURL(join(plugin, 'index.js')))
const tools = new Map()
const agent = {id:'phase5', session:{}, ctx:{tools:{register:()=>()=>{}}}}
apply({effect:fn=>fn(), tools:{register:t=>tools.set(t.name, t)}}, config)
const open = signal => tools.get('video_open').execute({path:media}, {agent, signal})
const files = async () => readdir(config.cacheDir, {recursive:true})
const stages = names => names.filter(n => n.endsWith('-checkpoint'))
const manifests = names => names.filter(n => n.endsWith(sep + 'manifest.json'))
const control = new AbortController()
const signal = action === 'deadline' ? AbortSignal.timeout(75) : control.signal
let settled = false
const result = open(signal).then(() => 'opened', err =>
  /cancelled/i.test(err.message) || ['AbortError', 'TimeoutError'].includes(err.name)
    ? 'cancelled' : 'other_error').finally(() => { settled = true })
if (action === 'cancel') {
  // Wait for real index staging, keeping the worker, lock and publication path intact.
  while (!settled) {
    await pause(10)
    if (stages(await files()).length) {
      control.abort()
      break
    }
  }
}
assert.equal(await result, 'cancelled')
assert.equal(signal.aborted, true)
const after = await files()
assert.equal(manifests(after).length, 0)
assert.equal(after.some(n => n.startsWith('active-journal-v3' + sep)), false)
assert.deepEqual(await readdir(process.env.TMPDIR), [])
const retry = await open()
const again = await open()
for (const row of [retry, again]) {
  assert.equal(row.video_sha256, hash)
  assert.equal(row.time_base, '1/1000')
  assert.equal(row.source_frames, 16)
}
assert.equal(retry.reused_index, false)
assert.equal(again.reused_index, true)
const done = await files()
assert.equal(manifests(done).length, 1)
assert.equal(stages(done).length, 0)
console.log(JSON.stringify({action, initial: [...tools.keys()].sort(),
  checkpoints_after_abort: stages(after).length, published_after_abort: manifests(after).length,
  retry_reuse:[retry.reused_index, again.reused_index], checkpoints_after_retry:stages(done).length}))
