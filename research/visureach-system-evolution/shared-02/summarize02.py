"""Audit immutable statistical controls then render same-trajectory tables."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import json,statistics

STAGES=(1,2,3,5,10)
IO=('rchar','wchar','read_bytes','write_bytes')
NEW={'D1','D2','D3','CD'}

def req(x,why):
    if not x:raise ValueError(why)
def read(path):
    with path.open() as f:
        for line in f:
            if line.endswith('\n') and line.strip():yield json.loads(line)

def native(q):
    es=q['events']
    p=next(r for r in es if r['kind']=='prepare')
    e=[r for r in es if r['kind']=='proof']
    t=tuple(r for r in es if r['kind']=='round')
    return p,e,t

def parity(q):
    p,e,t=native(q)
    req(e and len(e)==1 and t,'missing full-request proof')
    e=e[0]['proof']
    req(e['observations']==2 and len(e['seals'])==2 and e['decoded_legs']>=4 and
        e['decoded_total']>=4 and e['verdicts'][-1]=='UNKNOWN','wrong original proof/unknown scope')
    req(all(x['receipt']['status']=='COMPUTED' and x['receipt']['outside']=='NOT_COMPUTED'
            and x['receipt']['evidence']=='NOT_OBSERVED' and x['decode']['decoder_log_missing']==0
            for x in t),'changed support or missing trace')
    for x in t:
        if x['query'][0]=='dacf':
            req(x['data_rows']==p['frames']-1 and x['receipt']['accounting']['edges']==p['frames']-1,
                'incomplete all-frame DACF support')
    return [p['binding'],p['source'],p['frames'],[(x['query'],x['result'],x['data_rows'])for x in t],
            e['seals'],e['verdicts'],e['fraction_channel_delta_at_least_20']]

def record(q):
    p,e,t=native(q);e=e[0];end=q['events'][-1]
    req(end['kind']=='done','worker quit before completion')
    by=defaultdict(list)
    for x in end['operations']:by[x['kind']].append(x)
    ta,=by['node_delivery_trace']
    req(ta['starts'].count('decode')>=4 and len(ta['decoded'])>=4 and
        all(x['errors']==0 and x['encoded']==1 for x in ta['decoded']),'unverified native inference')
    isnew=q['lane'] in NEW
    req(ta['starts'].count('imported_clock')==int(isnew)
        and ta['starts'].count('clock')==int(not isnew),'wrong native clock route')
    w=lambda rs:sum(r['wall']for r in rs)
    r1=t[0]['cumulative']
    report={'prepare':p['cost']['wall'],'q1':r1['wall'],'proof':e['cumulative']['wall'],
      'proof_tail':e['cost']['wall'],'setup_cpu':p['cost']['cpu'],
      'cum':{n:(e['cumulative'] if n==1 else t[n-1]['cumulative']) for n in range(1,len(t)+1)},
      'wall':end['cost']['wall'],'cpu':end['cost']['cpu'],'sampled':q['sampled'],
      'io':{a:end['cost'][a]for a in IO},'analysis':dict(end['analysis']),
      'proof_decoded':e['proof']['decoded_total'],'stream_decode':w(by['node_decode']),
      'node_sha_time':w(by['node_identity']),'node_open':w(by['rpc_video_open']),
      'node_probe':w(by['node_ffprobe']),'node_probe_count':len(by['node_ffprobe']),
      'native_ew_clock':p['native_probe']['wall'],
      'proof_delivery':w(by['rpc_delivery_request']),'proof_verify':w(by['rpc_claim_verify']),
      'node_setup':w(by['stage_native_plugin']),
      'extra_plan_residual':max(0,e['cost']['wall']-w(by['rpc_delivery_request'])-w(by['rpc_claim_verify'])-
          w(by['rpc_video_open'])-w(by['rpc_observation_goal'])-w(by['stage_native_plugin'])),
      'handoff':next((x.get('handoff')for x in q['events']if x['kind']=='promotion'),None),
      'at':{x['k']: {'op':x['query'][0],'pts':x['query'][1:], 'wall':x['cost']['wall'],
          'cpu':x['cost']['cpu'],'read_bytes':x['cost']['read_bytes'],'decode':x['decode'],
          'accounting':x['receipt']['accounting'],'retention':x['retention']}for x in t}}
    report['import_clock_time']=sum(x['wall']for x in end['index']if x['kind']=='clock_handoff')
    report['canonical_probe']=sum(x['wall']for x in end['index']if x['kind']=='unified_ffprobe')
    return report

def med(records,key):
    return statistics.median(key(x) for x in records)
def f(x):return f'{x:.2f}'
def mb(x):return x/(1<<20)
def counts(x):return f'{int(x):,}' if x==int(x) else f'{x:,.1f}'
def emit(groups):
    lines=[]
    for label,raw in groups.items():
        complete=[x for x in raw if x['status']=='complete']
        profiles=defaultdict(list)
        verification=[parity(x)for x in complete]
        req(all(x==verification[0]for x in verification),'not the same source, clock, samples, measurements or original proof')
        for x in complete:profiles[x['lane']].append(record(x))
        q=next(iter(profiles.values()),[None])[0]
        if q is None:continue
        case=raw[0]['case']
        rounds=len(native(raw[0])[2])
        count=verification[0][2]
        seq='→'.join(x['lane'] for x in raw)
        lines+=[f'## {label} · #{case}（{count:,} 帧）',
                f'轨迹 {rounds} 轮，运行顺序 {seq}。{len(complete)}/{len(raw)} 个任务完成且输出逐项相同。表为各臂运行中位数。', '',
                '|路径|n|准备 s|首查询 s|双原图核验 s|总墙钟 s|总 CPU s|峰 RSS / PSS MiB|临盘峰 MiB|分析解码 / 送出帧次|原图解码帧次|',
                '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        values={}
        for k,s in profiles.items():
            m=lambda name:med(s,lambda x:x[name])
            ms=lambda name:med(s,lambda x:mb(x['sampled'][name]))
            da=lambda n:med(s,lambda x:x['analysis'][n])
            mc=[m(kx)for kx in ('prepare','q1','proof','wall','cpu')]
            lines.append(f'|{k}|{len(s)}|'+'|'.join(map(f,mc)) +
                         f'|{f(ms("rss"))} / {f(ms("pss"))}|{f(ms("disk"))}|{counts(da("decoded_confirmed"))} / {counts(da("emitted_confirmed"))}|{counts(m("proof_decoded"))}|')
            values[k]=[mc[-2],mc[-1],ms('pss'),ms('disk'),da('decoded_confirmed')]
        pareto=[k for k,a in values.items()if not any(all(b1<=a1 for a1,b1 in zip(a,b))
             and any(b1<a1 for a1,b1 in zip(a,b))for j,b in values.items()if j!=k)]
        lines+=['',f'同一轨迹五维 Pareto（墙钟、CPU、PSS、临时磁盘、分析解码）：{", ".join(pareto)}。样本数不是统计置信区间。','']
        lines+=['|路径|1*|2|3|5|10|FFprobe 首环节 s|Node FFprobe s|Node 解码 s|回执独立重解码 RPC s|本机逻辑读 / 物理读 MiB|',
                 '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for k,s in profiles.items():
            m=lambda y:med(s,y)
            cumulative=[f(m(lambda x:x['cum'][n]['wall']))if n in s[0]['cum']else '—'for n in STAGES]
            attrib=[f(m(lambda x:x[y]))for y in ('native_ew_clock','node_probe','stream_decode','proof_verify')]
            io=[f(m(lambda x:mb(x['io'][y])))for y in ('rchar','read_bytes')]
            lines+=[f'|{k}|'+'|'.join(cumulative+attrib+[f'{io[0]} / {io[1]}'])+'|']
        lines+=['','*第 1 轮含核验两张预先指定原图；前表“首查询”不含核验。RPC 与子进程计时是嵌套的，不相加。外部监控约 100ms 采样；磁盘列是临时文件分配峰值，不是块设备读量。','']
        if rounds>=9:
            lines+=['|路径|第 9 轮墙钟 / 解码帧次|第 10 轮墙钟 / 解码帧次|Gray 峰 MiB|Gray 命中次数（第 10 轮累计）|',
                    '|---|---:|---:|---:|---:|']
            for k,s in profiles.items():
                def d(j):
                    return f(med(s,lambda x:x['at'][j]['wall']))+' / '+counts(med(s,lambda x:x['at'][j]['decode']['decoded_confirmed']))
                g=f(med(s,lambda x:mb(x['at'][10]['retention'].get('gray',[0,0])[1])))
                hits=int(med(s,lambda x:x['at'][10]['retention'].get('gray_hits',0)))
                lines+=[f'|{k}|{d(9)}|{d(10)}|{g}|{hits}|']
            lines+=['']
        for k in profiles:
            if k=='D0':continue
            reference='D1' if k in ('D2','D3') else 'C0' if k=='CD' else 'D0'
            if reference not in profiles:continue
            s,t=profiles[k],profiles[reference]
            checkpoints=sorted(s[0]['cum'].keys() & t[0]['cum'].keys())
            changes=[med(t,lambda x:x['cum'][n]['wall'])-med(s,lambda x:x['cum'][n]['wall']) for n in checkpoints]
            payback=next((n for i,n in enumerate(checkpoints) if all(x>0 for x in changes[i:])),None)
            lines+=[f'- {k} 对 {reference}：各轮已观察停点始终维持墙钟转正的首轮 = {payback if payback is not None else "未出现"}。']
        lines+=['']
    return '\n'.join(lines)

def main():
    p=ArgumentParser();p.add_argument('records',type=Path,nargs='+');args=p.parse_args()
    groups={f.stem:list(read(f))for f in args.records}
    for k,v in groups.items():
        req(v and len({r['case'] for r in v})==1 and len({r['random_revisit'] for r in v})==1,
            'mixed or empty replay '+k)
    print('# Shared-02 · 配对计量表\n')
    print(emit(groups).rstrip())
if __name__=='__main__':main()
