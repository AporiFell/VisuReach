// Local test driver for the real DSH profile, Agent, Native executor and attachment store.
// No generation or external provider. Commands come only from this pilot's frozen trace.
import {runProfile} from '@deepseek-ai/dsh/profile-boot'
import {createLaunchEnvironmentSnapshot} from '@deepseek-ai/dsh-launch-environment'
import {LlmAdapter} from '@deepseek-ai/dsh-llm'
import {createInterface} from 'node:readline'
import {readFileSync, writeFileSync, mkdirSync, symlinkSync} from 'node:fs'
import {join} from 'node:path'
import {randomUUID} from 'node:crypto'

const [pkg, config] = process.argv.slice(2)
const dir = join(process.env.DSH_HOME,'profiles','mie')
mkdirSync(join(dir,'node_modules'),{recursive:true})
symlinkSync(pkg,join(dir,'node_modules','dsh-visureach'),'dir')
writeFileSync(join(dir,'package.json'),JSON.stringify({private:true,dependencies:{'dsh-visureach':JSON.parse(readFileSync(join(pkg,'package.json'))).version},dsh:{profile:{bundles:[]}}}))
const services=['session-projection','attachment-local','llm','session','system-prompt','tools','tool-executor-native','agent','agent-loop']
const entries=services.map(id=>({id,name:'@deepseek-ai/dsh-'+id}))
entries.push({id:'dsh-video-observer',name:'dsh-visureach',config:JSON.parse(readFileSync(config))})
writeFileSync(join(dir,'cordis.patch.yml'),JSON.stringify([{insert:entries}]))
const environment=createLaunchEnvironmentSnapshot([{source:'process',values:process.env}])
const {ctx,shutdown}=await runProfile({profile:'mie',environment,patchFiles:[],args:[]})
class MetadataOnly extends LlmAdapter {
  async resolveModel(provider,id) {
    return {provider,id,name:id,inputModalities:['text','image'],contextWindow:32768}
  }
  async *stream() { throw Error('generation prohibited') }
}
ctx.llm.registerAdapter(['offline'],new MetadataOnly())
const handle=await ctx.agents.create({sessionId:randomUUID(),agentOptions:{provider:'offline',model:'fixture'}})
const {agent}=handle
async function call(name,args,owner=agent,signal=AbortSignal.timeout(30000)) {
  const batch=await ctx.tools.execute({agent:owner,signal,
    calls:[{type:'tool-call',id:randomUUID(),name,arguments:JSON.stringify(args)}]})
  const result=batch.results[0].result
  const content=[]
  for(const b of result.content) {
    if (b.type==='image') {
      const file=await ctx.attachments.readImage(b.attachment)
      content.push({type:b.type,data:Buffer.from(file.data).toString('base64')})
    } else content.push(b)
  }
  return {isError:result.isError,content}
}
for await(const line of createInterface({input:process.stdin})) {
  const {id,method,params}=JSON.parse(line)
  let result
  if (method==='schemas') result=ctx.tools.schemas(agent)
  else if (method==='tools/call') result=await call(params.name,params.arguments)
  else if (method==='pilot-pairs') {
    const {pairs}=await import('./pairs.mjs')
    result=await pairs(ctx,agent,call,params)
  }
  else throw Error('unknown driver request')
  process.stdout.write(JSON.stringify({id,result})+'\n')
}
await handle.dispose()
await shutdown.shutdown(0)
