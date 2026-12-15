import assert from 'node:assert/strict'
import {createServer} from 'node:http'
import {readFile, mkdtemp, writeFile, readdir, rm} from 'node:fs/promises'
import {join, resolve, dirname} from 'node:path'
import {tmpdir} from 'node:os'
import {execFileSync} from 'node:child_process'
import {apply} from './index.js'

const [pythonPath, speech, model] = process.argv.slice(2)
if (!model) throw Error('Usage: node verify_media.mjs <python> <English speech MP4 without subtitles> <GGML model>')
const bytes = await readFile(speech)
const root = await mkdtemp(join(tmpdir(), 'vr-media-'))
const server = createServer((req,res) => {
  res.writeHead(200, {'Content-Type':'video/mp4','Content-Length':bytes.length})
  res.end(bytes)
})
await new Promise(resolve => server.listen(0,'127.0.0.1',resolve))
try {
  const tools = new Map()
  const agent = {id:'media-test', session:{}, ctx:{tools:{register:()=>()=>{}}}}
  const call = (name,args) => tools.get(name).execute(args,{agent})
  const cookiesFile = join(root,'cookies.txt')
  const jar = '# Netscape HTTP Cookie File\n'
  await writeFile(cookiesFile,jar)
  apply({effect:fn=>fn(),tools:{register:t=>tools.set(t.name,t)}},
    {ic01:true,disclosureMode:'dynamic',cacheDir:root,pythonPath,cookiesFile,
     whisperModel:resolve(model),whisperLanguage:'en'})
  const path = 'http://127.0.0.1:' + server.address().port + '/clip.mp4'
  const opened = await call('video_open',{path,use_cookies:true})
  assert.deepEqual(await readFile(opened.downloaded_path),bytes)
  assert.equal(await readFile(cookiesFile,'utf8'),jar)
  assert.deepEqual(await readdir(dirname(opened.downloaded_path)),['source.mp4'])
  const result = await call('video_text_search',{start:0.1,end:6})
  console.log(result.status,result.channel,result.items,result.reason)
  assert.equal(result.channel,'asr')
  assert.ok(result.items.some(i=>i.text.trim() && i.start_seconds>=0.1 && i.end_seconds<=6))
  const sub = join(root,'test.srt')
  await writeFile(sub,'1\n00:00:01,000 --> 00:00:02,000\nSubtitle test\n')
  const file = join(root,'sub.mkv')
  execFileSync('ffmpeg',['-v','error','-i',speech,'-i',sub,'-map','0','-map','1','-c','copy',file])
  await call('video_open',{path:file})
  const text = await call('video_text_search',{channel:'auto',query:'test'})
  assert.equal(text.channel,'subtitle')
  assert.equal(text.items[0].text,'Subtitle test')
  console.log('Media checks passed')
} finally {
  server.close()
  await rm(root,{recursive:true,force:true})
}
