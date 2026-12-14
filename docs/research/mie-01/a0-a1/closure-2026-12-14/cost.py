"""A0-priced capacity scenarios only. No candidate calls or resampling."""
import json
import math
import statistics
from pathlib import Path

if not __debug__:
    raise RuntimeError('assertions required')
p=Path(__file__).resolve().parents[1]/'receipts'
raw=(p/'pilot.jsonl').read_bytes().splitlines(keepends=True)
rows=list(map(json.loads,raw))
pair_raw=(p/'pairs.json').read_bytes()
pairs=json.loads(pair_raw)
mean=statistics.mean
hosts=['mcp','dsh']
single=['cold','hot','adjacent','return','restart','revision','update']
parallel=['dual','cancel_one','cancel_all']
prefix=[['fresh'] for _ in range(4)]+[['fresh','restart'],['fresh','restart','revision'],['seed','update']]
# Per treatment, charge full measured processes including preparation and cleanup through exit.
def record(group):
    return [mean(x['process_ns'] for x,_ in group)/1e9,
            mean(x['cpu_us'] for x,_ in group)/1e6,
            mean(len(b) for _,b in group), len(group)/6]
def add(items):
    return [sum(v) for v in zip(*items)]
def scale(row,n):
    return [x*n for x in row]

prices={}
bundled=[]
noise=[]
for host in hosts:
    table={}
    for e in ('fresh','restart','revision','seed','update'):
        g=[(x,b) for x,b in zip(rows,raw) if (x['host'],x['event'])==(host,e)]
        assert len(g)==6
        table[e]=record(g)
        for i in range(len(g[0][0]['rows'])):
            s=statistics.stdev(math.log(x['rows'][i]['complete_ns']/1e6) for x,_ in g)
            noise.append((s,math.ceil(2*((1.644854+.841621)*s/math.log(.90/.85))**2)))
    bundled.append(add(table.values()))
    prices[host]={name:add(table[e] for e in chain) for name,chain in zip(single,prefix,strict=True)}
# DSH only. Non-batch residual charged once PER pair to provision separate processes.
seconds=pairs['process_ns']/1e9
overhead=seconds-sum(x['elapsed_ms']/1000 for x in pairs['pairs'])
assert overhead>0
for i,name in enumerate(parallel):
    batch=mean(x['elapsed_ms']/1000 for x in pairs['pairs'] if x['cancel_count']==i)
    wall=overhead+batch
    for host in hosts:
        prices[host][name]=[wall,wall*pairs['cpu_us']/1e6/seconds,len(pair_raw),1]

def upper(n,m):
    return -math.expm1(math.log(.05/m)/n)
def floor_n(m):
    n=math.ceil(math.log(.05/m)/math.log1p(-.005))
    assert upper(n,m)<=.005<upper(n-1,m)
    return n

def estimate(unit,n,layers,arms,cells):
    units=n*layers*arms
    wall,cpu,log,starts=scale(unit,units)
    return dict(n=n,paired_blocks=cells*n*layers,treatment_cells=cells*units,
                launches=round(starts),wall_hours=wall/3600,cpu_hours=cpu/3600,
                days_at_80pct=wall/86400/.8,receipt_GiB=log/2**30,
                disk_if_each_launch_retains_max_GiB=starts*disk/2**30)
def scenario(m,layers,arms,loads,hs=hosts,n=None):
    n=n or 6*math.ceil(floor_n(m)/6)
    unit=add(prices[h][k] for h in hs for k in loads)
    return dict(m=m,zero_bound=upper(n,m),**estimate(unit,n,layers,arms,len(loads)*len(hs)))
allrows=rows+[pairs]
disk=max(x['cache']['allocated']+x['host_files']['allocated'] for x in allrows)
full=single+parallel
out=dict(
    A0_service_peak_RSS_B={h:max(x['rss_peak_B'] for x in rows if x['host']==h) for h in hosts},
    pair_peak_RSS_B=pairs['rss_peak_B'],max_exit_files_B=disk,
    pair_residual_seconds=overhead,log_sd_and_planning_n_range=[min(noise),max(noise)],
    prices_seconds_cpu_seconds_log_B_launches=prices,
    exact={m:[floor_n(m),upper(floor_n(m)-1,m),upper(floor_n(m),m)] for m in (1,4,10,20,60,200,600,800,2400)},
    full_floor=scenario(2400,4,3,full,n=floor_n(2400)),
    full=scenario(2400,4,3,full,n=2304),
    single_workloads_only=scenario(2400,4,3,single,n=2304),
    paired_proxy_only=scenario(2400,4,3,parallel,n=2304),
    # Alternative packaging of 7 single workloads as 5 processes per host.
    bundled_single_only=estimate(add(bundled),2304,4,3,14),
    combined_global_IUT=scenario(1,4,3,full),
    fixed_sequence_first=scenario(1,1,3,full),
    layer_IUT_bonferroni=scenario(4,4,3,full),
    primary_LP_only=scenario(800,4,2,full),
    primary_LP_keep_S=scenario(800,4,3,full),
    scoped_all_contrasts=scenario(60,1,3,['cold','hot'],['mcp']),
    scoped_L1=scenario(20,1,2,['cold','hot'],['mcp']),
    illustrative_pilot=scenario(20,1,2,['cold','hot'],['mcp'],n=30),
    bootstrap=dict(draws_per_cell=5000000,index_draws=5000000*2304*80,
                   int32_bytes_per_cell=5000000*2304*4,expected_tail=5000000*.05/2400))
print(json.dumps(out,indent=2,sort_keys=True))
