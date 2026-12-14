// Research preload only. Forward original operations and record names and clocks, never payloads.
import { registerHooks, syncBuiltinESMExports } from 'node:module'
import { performance } from 'node:perf_hooks'
import child from 'node:child_process'
import { basename } from 'node:path'
import { appendFileSync } from 'node:fs'

const now = () => Number(process.hrtime.bigint()) / 1e6
const log = []
const boot = performance.nodeTiming
log.push(['preload', now(), performance.now(), boot.bootstrapComplete])
registerHooks({
  load(url, context, nextLoad) {
    const start = now()
    const result = nextLoad(url, context)
    if (url.startsWith('file:')) log.push(['load', start, now(), basename(url)])
    return result
  }
})
const spawn = child.spawn
child.spawn = function (cmd, args, ...opts) {
  const start = now()
  const proc = Reflect.apply(spawn, this, [cmd, args, ...opts])
  const exe = args.find(s => typeof s === 'string' && s.endsWith('.py')) || cmd
  proc.once('close', code => log.push(['child', start, now(), basename(exe), code]))
  return proc
}
syncBuiltinESMExports()
const stringify = JSON.stringify
const parse = JSON.parse
JSON.parse = function (...args) {
  const obj = Reflect.apply(parse, this, args)
  if (obj?.jsonrpc === '2.0' && obj.method) log.push(['request', now(), obj.id])
  return obj
}
JSON.stringify = function (...args) {
  const start = now()
  const data = Reflect.apply(stringify, this, args)
  if (args[0]?.jsonrpc === '2.0') log.push(['response', start, now(), args[0].id])
  return data
}
const convert = Buffer.prototype.toString
Buffer.prototype.toString = function (...args) {
  const start = now()
  const data = Reflect.apply(convert, this, args)
  if (args[0] === 'base64') log.push(['base64', start, now(), this.length])
  return data
}
process.once('exit', () => appendFileSync(process.env.VR8_LOG, stringify({node:log}) + '\n'))
