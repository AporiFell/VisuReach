import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual } from 'node:util';

function build(d, name = '644', curve = d.cumulative644_s) {
  const modes=[..."ABCDEFG"], cases=["644","381","298","H02","H03"];
  const round=n=>n==null?'—':n.toFixed(2);
  const rows=[], front={};
  function grid(names,items){
    rows.push('|'+names.join('|')+'|','|---|'+'---:|'.repeat(names.length-1));
    for(const row of items) rows.push('|'+row.join('|')+'|');
    rows.push('');
  }
  rows.push('# Shared-03 · 主对照与资源曲线','',
    '每源每臂各一次。秒与 MiB 均按运行时打印精度保留。首查询与首轮核验从任务开始累计，总墙钟含清理。临盘含计量日志。原图解码单列，分析帧次合计 FFmpeg 解码和 PyAV 返回帧。FFprobe 的时钟帧记录另计，A–E 各为该源总帧数，F/G 为零次独立全探测。','',
    '六维前沿同时最小化墙钟、CPU、峰 RSS、峰 PSS、峰临盘和解码量。原运行的解码量含原图，原始日志离线后无法重新核对其未舍入值。可复算列直接使用已发布精度和分析解码帧次。两列对微小差异敏感。','');
  for (const c of cases) {
    const x=d.primary[c];
    front[c]=modes.filter(a=>!Object.values(x).some(b=>b.slice(2,8).every((v,j)=>v<=x[a][j+2])&&b.slice(2,8).some((v,j)=>v<x[a][j+2]))).join('');
  }
  grid(['视频','组内执行顺序','原运行前沿','可复算前沿'], cases.map(c=>[c,d.order[c],d.pareto_before_rounding[c],front[c]]));
  for(const c of cases){
    rows.push('## '+c,'');
    grid(['臂','首查询','首轮核验','总墙钟','CPU','RSS','PSS','临盘','分析帧次','原图帧次','Seek 批次'],modes.map(m=>{
      const v=d.primary[c][m];
      return [m,...v.slice(0,7).map(round),...v.slice(7).map(x=>x??'—')];
    }));
  }
  rows.push('## 644 逐轮','', '![644 时间曲线](644.svg)','',
    '第一列为准备，R1 含原图交付和独立验证，R7 请求完整 DACF。F/G 仍须返回并校验完整结果。末列未含清理。增量由保留两位小数的连续停点相减，包含轮间驱动开销。','');
  const headers=['臂','准备',...Array.from({length:12},(_,i)=>`R${i+1}`)];
  const delta={};
  for(const m of modes)delta[m]=curve[m].map((v,i,a)=>i?v-a[i-1]:v);
  for(const [title,x] of [['累计秒',d.cumulative644_s],['增量秒',delta],['实际分析帧次',d.analysis644_frames]]){
    rows.push('### '+title,'');
    grid(headers,modes.map(m=>[m,...x[m].map(v=>title.endsWith('秒')?round(v):v)]));
  }
  rows.push('## 298 单类缓存消融','',
    '同一个已建立时钟和像素摘要的起点，清除扫描驻留，单独测量七轮 R0/R3/R4 交叉及重复请求。none 保留全部缓存。末次对照只有时间字段可恢复。第二段与其他诊断争用 CPU，不能将墙钟差直接归因于缓存。','');
  grid(['关闭项','墙钟','CPU','Seek','解码','SIFT 构建','LK 调用','轨迹构建','新关系根'],d.cache298.map(v=>v.map((x,i)=>i===1||i===2?x.toFixed(3):x??'—')));
  rows.push('## 记录边界','',
    '原始汇总值保存在 [observed.json](observed.json)。独立验收时可运行 [replay03.sh](../replay03.sh) 重建五源全量日志及各轮时间表。当前仓库中仅 #644 保留了全体主臂的 13 个时间停点。未拼入未完成复核的追加跑次。','');
  const colors=['#475569','#1d4ed8','#b45309','#c02666','#7e57c2','#007665','#0084a8'];
  const svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="828" viewBox="0 0 1160 828">',
    '<rect width="1160" height="828" fill="#fcfdff"/>','<g font-family="Noto Sans CJK SC,Microsoft YaHei,sans-serif">'];
  function label(x,y,value,size=15,color='#44586c',bold=false,anchor='start'){
    svg.push(`<text x="${x}" y="${y}" font-size="${size}" text-anchor="${anchor}" fill="${color}" font-weight="${bold?700:400}">${value}</text>`);
  }
  label(42,47,name+'   /   首轮准备与 12 轮观察',27,'#142538',true);
  label(1110,44,'SHARED 03     •     D1',14,'#4b6479',true,'end');
  const names=['D1 顺序','精确 Seek','D3 顺序','D3 Seek','独立预扫','融合','融合驻留'];
  modes.forEach((m,i)=>{
    let x=42+i*154;
    svg.push(`<rect x="${x}" y="76" width="10" height="10" fill="${colors[i]}"/>`);
    label(x+16,88,m+'  '+names[i],15,colors[i],true);
  });
  for (const cumulative of [true,false]) {
    const top=cumulative?154:508,h=236;
    const values=cumulative?curve:delta;
    const max=Math.max(...Object.values(values).flat());
    const lo=Math.min(...Object.values(values).flat());
    const step=Math.ceil(max/5/(max>80?50:5))*(max>80?50:5);
    const bottom=Math.floor(Math.log10(lo)), topLog=Math.ceil(Math.log10(max/1.99))+0.3;
    const ratio=cumulative?v=>v/(5*step):v=>(Math.log10(v)-bottom)/(topLog-bottom);
    label(42,top-23,cumulative?'累计时间（秒）':'相邻停点增量（秒，对数刻度）',18,'#142538',true);
    label(1110,top-23,cumulative?'R1 包含两张原图的交付与独立核验':'根据累计值计算，含轮间开销',14,'#44586c',false,'end');
    svg.push(`<rect x="651" y="${top}" width="46" height="${h}" fill="#e5edf7"/>`);
    for(const tick of (cumulative?Array.from({length:6},(_,i)=>i*step):Array.from({length:1+Math.floor(topLog)-bottom},(_,i)=>10**(bottom+i)))){
      const y=top+h*(1-ratio(tick));
      svg.push(`<path d="M86 ${y.toFixed(2)}h1008" stroke="#d9e3ee" fill="none"/>`);
      label(71,Math.round(y+5),tick,13,'#44586c',false,'end');
    }
    for(let i=0;i<13;i++)label(86+84*i,top+h+25,i?'R'+i:'准备',14,'#44586c',i===7,'middle');
    for(const m of 'ACDEGBF'){
      const color=colors[modes.indexOf(m)];
      let pts=values[m].map((v,i)=>{
        if(!(ratio(v)>=0&&ratio(v)<=1))throw Error('axis');
        return `${86+84*i},${(top+h*(1-ratio(v))).toFixed(2)}`;
      });
      svg.push(`<polyline points="${pts.join(' ')}" stroke="${color}" stroke-width="2.4" ${'CDE'.includes(m)?'stroke-dasharray="7 5"':''} fill="none"/>`);
      pts.forEach((pt,i)=>{
        let [x,y]=pt.split(',');
        svg.push(`<circle cx="${x}" cy="${y}" r="3.6" fill="${color}" stroke="#fff" stroke-width=".8"><title>${m} · ${i?'R'+i:'准备'} · ${round(values[m][i])} s</title></circle>`);
      });
    }
  }
  label(42,806,'R7 全帧 DACF    /    R8 中段    /    R9、R11 随机跳转    /    R10 重复    /    R12 片尾',14);
  label(1110,806,'累计至 R12，清理另计',14,'#44586c',false,'end');
  return {table:rows.join('\n'),svg:[...svg,'</g>','</svg>',''].join('\n'),front};
}

function verify(files, make) {
  const read = name=>files['results/'+name];
  const list = name=>read(name).trim().split('\n').map(s=>JSON.parse(s));
  const ok = (test, error)=>{if (!test) throw Error(error);};
  const same = (a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const data=JSON.parse(read('observed.json'));
  const refs=list('certify.jsonl'), tests=list('controls.jsonl');
  const cold=JSON.parse(read('cold.json')), plugin=JSON.parse(read('mcp.json'));
  const valid=h=>typeof h==='string' && /^[0-9a-f]{64}$/.test(h);
  ok(refs.length===5&&new Set(refs.map(r=>r.source)).size===5,'source independence');
  let arms=0,edgeCount=0;
  for(const ref of refs) {
    const c=ref.case, x=data.primary[c];
    ok([ref.source,ref.binding,ref.keys,ref.bgr].every(valid),'certificate '+c);
    ok(Object.keys(x).sort().join('')==='ABCDEFG'&&
       [...data.order[c]].sort().join('')==='ABCDEFG','matrix '+c);
    for (const [m,v] of Object.entries(x)){
      ok(v.length===10&&v.every((a,i)=>Number.isFinite(a)&&a>=0||
        (a===null&&c==='644'&&m==='G'&&(i===0||i===8))),'measurements');
      ok(v[1]<=v[2] && v[7]>=ref.frames && v[8]!==0,'cost or count');
      if (c==='644'){
        const t=data.cumulative644_s[m], work=data.analysis644_frames[m];
        ok(t.length===13&&work.length===13&&t.every((u,i)=>!i||u>=t[i-1])
           &&t[1]===v[1]&&t[12]<=v[2],'644 timing');
        ok(work.reduce((a,b)=>a+b)===v[7]&&work['EFG'.includes(m)?0:7]===ref.frames,'644 work');
      }
      arms++;
      edgeCount+=ref.frames-1;
    }
    if(c[0]==='H'){
      const [choice,recovered]=list(c+'-source.jsonl');
      ok(choice.candidate===recovered.candidate && recovered.sha256===ref.source,'archival identity');
    }
  }
  const cases=['CFR','VFR','openB','offset','other',...refs.map(x=>x.case)];
  for(const c of cases) {
    const match=k=>tests.find(t=>t.case===c&&t.kind===k);
    const ord=match('ordered'), fault=match('future_hint'), event=ord.events.at(-1);
    ok(valid(ord.seal)&&event.kind==='bounded'&&!event.reject&&event.requested===ord.targets.length&&
       event.decoded<=event.cap.frames&&event.packets<=event.cap.packets,'seek '+c);
    ok(valid(fault.seal)&&fault.events[0].reject&&fault.events[1].kind==='walk','fallback '+c);
  }
  const faults=tests.find(r=>r.kind==='faults');
  ok(faults.invalid_rejected===5&&faults.exact_walk&&faults.faults.deadline==='deadline','negative controls');
  ok(cold.bad_hint_seconds===8 && cold.events.at(-2).decoded===1&&cold.events.at(-1).kind==='walk'
     &&cold.walk_seal==='7bb9a9ca0c41ac3d274fd7166cf3b7169cccbe673431c64d8cf0611b5c111503','historical fault');
  const [b,g]=plugin.arms;
  ok(plugin.rejected_previous_task&&b.profile==='B'&&g.profile==='G'&&
     ['outputs','originals','attachments'].every(k=>same(b[k],g[k])),'plugin equivalence');
  for(const a of plugin.arms){
    ok(a.verified===2&&a.audit.native.every(n=>!n.errors)&&
       a.audit.native.reduce((s,n)=>s+n.encoded,0)===4&&a.outputs[1]===a.outputs[2],'native proof');
  }
  ok(data.cache298.length===12&&data.cache298.every((r,i)=>r[0]===data.cache298[11-i][0]),'cache order');
  const report=make(data);
  ok(report.table===read('TABLES.md')&&report.svg===read('644.svg'),'render drift');
  return {
    study:'Shared-03', status:'PARTIAL', qcsf6:'PARTIAL',
    base:'387196564f1cfb7b6b3c15b2a8bf50c00f7c4737', architecture:'Shared-02 D1',
    implementation:'3556bd2f5996331d20c8b31649a3625a48053b20',
    aggregate_commit:'654b05c70da9f4db3186952eeab4fb88beecafef',
    evidenweft:'323df669bb806984e18c25b3a75756504d646491',
    native_tree:'3ab0ddd45badd4cc913182ca11a0706f5ea39953',
    paid_model_calls:0, production_default_changed:false, agent_QA:false,
    primary_replay:{sources:refs.length,arms,queries:12*arms,original_verifications:2*arms,
      dacf_adjacent_edges_checked_at_run_time:edgeCount,per_source_output_parity_at_run_time:true,
      raw_worker_logs_preserved:false,independent_reverification_requires_fresh_replay:true,
      per_round_aggregates_available:['644'],extra_reverse_runs_included:false},
    source_frame_counts:Object.fromEntries(refs.map(r=>[r.case,r.frames])),
    direct_controls:{ordered_batches:cases.length,forced_fallback_batches:cases.length,
      negative_faults:faults.faults,historical_bad_hint_frames:cold.events.at(-2).decoded,
      plugin_independent_originals:4,rejected_previous_task:plugin.rejected_previous_task},
    rounded_analysis_pareto:report.front,
    missing_fields:['644.G.first_query_s','644.G.native_proof_frames','cache298.last.counters'],
    scope:'Exact local measurements and independently checked native frames only. Semantic support remains unknown.'
  };
}

const root = fileURLToPath(new URL('.',import.meta.url));
const files = {};
for (const key of ['observed.json','certify.jsonl','controls.jsonl','cold.json','mcp.json',
                    'H02-source.jsonl','H03-source.jsonl','TABLES.md','644.svg']) {
  files['results/'+key]=readFileSync(join(root,'results',key),'utf8');
}
const actual=verify(files,build);
const expected=JSON.parse(readFileSync(join(root,'CHECKPOINT.json'),'utf8'));
if(!isDeepStrictEqual(actual,expected)) throw Error('checkpoint drift');
console.log('Published summary and controls agree. QCSF-6 PARTIAL. Raw replay is a separate check.');

if(process.argv[2]){
  // Run only on a fresh primary replay after summarize03.py has checked every arm.
  const dest=process.argv[2];
  const d=JSON.parse(files['results/observed.json']);
  for(const name of Object.keys(d.primary)){
    const logs=readFileSync(join(dest,name+'.jsonl'),'utf8').trim().split('\n').map(s=>JSON.parse(s));
    if(logs.length!==7||logs.map(x=>x.lane).sort().join('')!=='ABCDEFG') throw Error('incomplete primary matrix');
    const curve={};
    for(const x of logs){
      const p=x.events.find(e=>e.kind==='prepare');
      const proof=x.events.find(e=>e.kind==='proof');
      const rounds=x.events.filter(e=>e.kind==='round');
      if(x.status!=='complete'||x.case!==name||rounds.length!==12)throw Error('invalid replay');
      curve[x.lane]=[p.cost.wall,proof.cumulative.wall,...rounds.slice(1).map(r=>r.cumulative.wall)];
    }
    writeFileSync(join(dest,name+'.svg'),build(d,name,curve).svg,{flag:'wx'});
  }
}
