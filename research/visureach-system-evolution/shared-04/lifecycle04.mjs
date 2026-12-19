// Programmatic DSH registration, distinct from the stdio transport tests.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtemp, readdir, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const root = await mkdtemp(join(tmpdir(),'host-test-'))
const plugin = process.env.SHARED_PLUGIN ? pathToFileURL(resolve(process.env.SHARED_PLUGIN,'index.js')) :
  new URL('../../../video_observer_offline060/index.js',import.meta.url)
const {apply} = await import(plugin)
const tools = new Map(), disposers = []
const ctx = {tools:{register:tool=>tools.set(tool.name,tool)},effect:fn=>disposers.push(fn())}
const video = join(root,'control.mp4')
let allow = true
const originalTemp = process.env.TMPDIR
process.env.TMPDIR = root
const host = id=>({agent:{id,session:{}}})
const a = host('first'), b = host('second')
const call = (exec,name,args={})=>tools.get(name).execute(args,exec)
const open = exec=>call(exec,'video_open',{path:video})
const addresses = exec=>call(exec,'frame_addresses',{ordinals:[1,5]})
const workers = async()=> (await readdir(root)).filter(x=>x.startsWith('visureach-')).length
try {
  execFileSync('ffmpeg',['-v','error','-f','lavfi','-i','testsrc2=s=640x360:r=24:d=4',
    '-c:v','libx264','-g','16','-bf','3',video])
  apply(ctx,{pythonPath:process.env.SHARED_PYTHON,cacheDir:join(root,'cache'),
    sharedExecution:{profile:'B',authorize:path=>allow && path===video}})
  const abort = new AbortController()
  const pending = open({...a,signal:abort.signal})
  const refused = assert.rejects(open(a),/busy/)
  setTimeout(()=>abort.abort(),80)
  await Promise.all([assert.rejects(pending),refused])
  assert.equal(await workers(),0)
  const [first,second] = await Promise.all([open(a),open(b)])
  assert.equal(first.clock,second.clock)
  assert.equal(await workers(),2)
  const [lo,hi] = (await addresses(a)).pts
  const measure = agent=>call(agent,'observe',{operation:'R0',lo,hi,limit:1})
  const initial = await measure(a), repeat = await measure(a), foreign = await measure(b)
  assert.ok(initial.accounting.new>0 && repeat.accounting.new===0 &&
    foreign.accounting.new===initial.accounting.new)
  assert.equal(repeat.whole_result_sha256,foreign.whole_result_sha256)
  allow = false
  await assert.rejects(addresses(a),/withdrawn/)
  assert.equal(await workers(),1)
  allow = true
  await assert.rejects(addresses(a))
  assert.deepEqual((await addresses(b)).pts,[lo,hi])
  for (const dispose of disposers) await dispose?.()
  assert.equal(await workers(),0)
  await assert.rejects(open(a))
  console.log(JSON.stringify({aborted:true,overlap_rejected:true,retry:true,concurrent_sessions:2,
    private_roots:true,revoked:true,disposed:true,remaining_workers:0}))
} finally {
  for (const dispose of disposers) await dispose?.()
  if (originalTemp) process.env.TMPDIR = originalTemp
  else delete process.env.TMPDIR
  await rm(root,{recursive:true,force:true})
}
