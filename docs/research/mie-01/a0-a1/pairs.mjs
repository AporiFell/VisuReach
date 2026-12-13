// Two independent DSH Agents, no shared candidate task or cache.
import {randomUUID} from 'node:crypto'
import assert from 'node:assert/strict'
import {performance} from 'node:perf_hooks'

export async function pairs(ctx,agent,call,{source,sha}) {
  const other=await ctx.agents.create({sessionId:randomUUID(),agentOptions:{provider:'offline',model:'fixture'}})
  const clients=[agent,other.agent]
  try {
    for(const [name,args] of [
      ['video_open',{path:source}],
      ['observation_goal',{goal:'Verify the ALPHA subtitle at its original source time.'}],
      ['observer_guide',{tool:'evidence_reference'}]
    ]) assert.equal((await call(name,args,other.agent)).isError,false)
    const trials=[]
    for(let j=0;j<6;j++) {
      for(const count of [0,1,2]) {
        const controllers=clients.map(()=>new AbortController())
        const start=performance.now()
        const stop=setTimeout(()=>controllers.slice(0,count).forEach(c=>c.abort()),50)
        const outcomes=await Promise.all(clients.map(async (client,i)=>{
          const r=await call('video_text_search',{channel:'subtitle',start:5.375,end:6.125,query:'ALPHA'},
                             client,controllers[i].signal)
          if(r.isError) {
            assert.equal(controllers[i].signal.aborted,true)
            assert(!r.content.some(c=>c.type==='image'||c.text?.includes('"result_ref"')))
            return {status:'cancelled',elapsed_ms:performance.now()-start}
          }
          const s=JSON.parse(r.content[0].text)
          assert.equal(s.source_sha256,sha)
          assert.deepEqual(s.items,[{start_seconds:5.375,end_seconds:6.125,text:'ALPHA'}])
          assert.equal(s.stream.index,3)
          assert.equal(s.stream.time_base,'1/1000')
          const first_ms=performance.now()-start
          const refs=await call('evidence_reference',{ids:[s.track_ref,s.result_ref]},client)
          const items=JSON.parse(refs.content[0].text).items
          assert.deepEqual(items.map(r=>r.id),[s.track_ref,s.result_ref])
          assert.deepEqual(items.map(r=>r.type),['track_metadata','subtitle'])
          assert(items.every(r=>r.integrity==='stored_result_hash_verified'))
          return {status:'issued',first_ms,elapsed_ms:performance.now()-start}
        }))
        clearTimeout(stop)
        trials.push({repeat:j,cancel_count:count,outcomes,elapsed_ms:performance.now()-start})
      }
    }
    return trials
  } finally {await other.dispose()}
}
