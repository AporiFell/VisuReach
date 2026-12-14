"""Planning from archived A0 only, plus generated numbers. No treatment execution."""
from collections import Counter
import csv
import heapq
import itertools
import json
import math
import random
import statistics
import sys
from lab import BASE, digest, emit

cold=['cold','restart','revision','update']
hot=['hot','adjacent','return']
pair=['dual','cancel_one','cancel_all']
hosts=['mcp','dsh']
layers=['probe','raw','parse','frame']
comparisons=['L/P','S/P','L/S']


def family():
    for h,l,w,c in itertools.product(hosts,layers,cold+hot+pair,comparisons):
        endpoints={'cpu_mean':(1.1,'bounded_paired_difference'),'failure_delta':(.005,'exact_discordant_upper')}
        if w in cold:
            for variable,percent in itertools.product(['first','finish'],[50,95]):
                endpoints[f'{variable}_p{percent}']=(1.05,'order_stat_ratio')
        if w in hot:
            endpoints.update(finish_p50=(.9,'order_stat_ratio'),finish_p95=(1.,'order_stat_ratio'))
        for endpoint,(limit,method) in endpoints.items():
            limited=h=='mcp' and l=='probe' and w in ('cold','hot') and c=='L/P'
            yield dict(host=h,layer=l,load=w,comparison=c,endpoint=endpoint,
                       unit='independent_media_cluster',direction='upper',null=f'parameter >= {limit}',
                       threshold=limit,method=method,limited_primary=int(limited),
                       capability='unsupported_proxy' if h=='mcp' and w in pair else 'unapproved')


def prices():
    lines=(BASE/'receipts/pilot.jsonl').read_bytes().splitlines(keepends=True)
    pp=(BASE/'receipts/pairs.json').read_bytes()
    batches=json.loads(pp)
    rows=[json.loads(line) for line in lines]
    assert len(rows)==60 and len(batches['pairs'])==18
    full=batches['process_ns']*1e-9
    overhead=full-sum(t['elapsed_ms'] for t in batches['pairs'])*.001
    table={}
    for h in hosts:
        for w in cold+hot:
            chain={'restart':['fresh','restart'],'revision':['fresh','restart','revision'],
                   'update':['seed','update']}.get(w,['fresh'])
            g=[(r,len(b)) for r,b in zip(rows,lines) if r['host']==h and r['event'] in chain]
            assert len(g)==6*len(chain)
            table[h,w]=[sum(x['process_ns'] for x,_ in g)/6e9,sum(x['cpu_us'] for x,_ in g)/6e6,
                        sum(n for _,n in g)/6,len(chain)]
        for i,w in enumerate(pair):
            batch=[t['elapsed_ms'] for t in batches['pairs'] if t['cancel_count']==i]
            assert len(batch)==6
            wall=statistics.mean(batch)*.001+overhead
            table[h,w]=[wall,wall*batches['cpu_us']/1e6/full,len(pp),1]
    disk=max(r['cache']['allocated']+r['host_files']['allocated'] for r in rows+[batches])
    return table,disk,max(x['rss_peak_B'] for x in rows+[batches])


def zero(m,n):
    return 1-(.05/m)**(1/n)


def binomial(n,p):
    # Normalize log probabilities to avoid underflow when p is close to one.
    logs=[0.]
    for k in range(n):
        logs.append(logs[-1]+math.log((n-k)/(k+1)*p/(1-p)))
    top=max(logs)
    weights=[math.exp(x-top) for x in logs]
    z=math.fsum(weights)
    return [x/z for x in weights]


def cut(n,p,alpha):
    # Largest k with Pr(X<=k) <= alpha. -1 means no passing observation.
    s=0.
    for i,x in enumerate(binomial(n,p)):
        s+=x
        if s>alpha:
            return i-1
    raise AssertionError


def failure(m,n):
    k=cut(n,.005,.05/m)
    return dict(max_discordant=k,power_if_p10_001=sum(binomial(n,.001)[:k+1]),
                all_zero_probability=.999**n,zero_upper=zero(m,n))


def ranks(n,p,m):
    # 1-based brackets for marginal quantile. Values outside 1..n are unbounded.
    return [cut(n,p,.025/m)+1,n-cut(n,1-p,.025/m)]


def budget(m,layers=4,n=None,limited=False):
    minimum=math.ceil(math.log(.05/m)/math.log(.995))
    assert zero(m,minimum)<=.005<zero(m,minimum-1)
    balanced=((minimum+5)//6)*6
    size=n or balanced
    units=[rate for (h,w),rate in table.items() if not limited or (h=='mcp' and w in ['cold','hot'])]
    wall,cpu,logs,starts=[math.fsum(col)*size*layers*3 for col in zip(*units)]
    return dict(m=m,minimum=minimum,balanced=balanced,n=size,blocks=size*layers*len(units),
                arms=size*layers*len(units)*3,starts=starts,hours=wall/3600,cpu_h=cpu/3600,
                days80=wall/69120,logs_GiB=logs/2**30,if_retained_GiB=disk*starts/2**30,
                **failure(m,size))


def streaming(n,B,chunk,tail,reference=False):
    # Synthetic correlated pairs. One stream per resample, independent of chunk partition.
    data=[(10+i%31,9+i%31+i%3) for i in range(n)]
    keep=B-math.ceil(B*(1-tail))+1
    heap=[]
    total=0
    full=[]
    for start in range(0,B,chunk):
        for i in range(start,min(B,start+chunk)):
            seed=int(digest(f'20261214|synthetic|{i}'.encode()),16)
            rng=random.Random(seed)
            both=[data[rng.randrange(n)] for _ in range(n)]
            a,b=zip(*both)
            k=math.ceil(.95*n)-1
            value=sorted(b)[k]/sorted(a)[k]
            if len(heap)<keep:
                heapq.heappush(heap,value)
            else:
                heapq.heappushpop(heap,value)
            total+=sum(b)-sum(a)
            if reference:
                full.append(value)
    if reference:
        assert sorted(full)[-keep]==heap[0]
    return dict(n=n,B=B,tail=tail,keep=keep,upper=heap[0],checksum=total)


def boundary_checks():
    # Independent integer combinatorics vs floating recurrence, for the proposed reduced design.
    n=1062
    out={}
    for percent in [50,95]:
        lo,hi=ranks(n,percent/100,10)
        den=100**n
        def tail(start,stop):
            return sum(math.comb(n,i)*percent**i*(100-percent)**(n-i) for i in range(start,stop))
        a,b=tail(0,lo),tail(hi,n+1)
        assert a*400<=den and b*400<=den
        assert tail(0,lo+1)*400>den and tail(hi-1,n+1)*400>den
        out[percent]=dict(lower_tail=a/den,upper_tail=b/den,ranks=[lo,hi])
    for size in (1062,2196,2304):
        m=2400 if size==2304 else 10
        k=cut(size,.005,.05/m)
        cdf=lambda k:sum(math.comb(size,i)*199**(size-i) for i in range(k+1))
        assert cdf(k)*20*m<=200**size<cdf(k+1)*20*m
    # Synthetic normalized CPU values. Conservative simultaneous ratio upper bound.
    eps=math.sqrt(math.log(400)/(2*n))
    cpu=lambda a,b:(a+eps)/(b-eps) if b>eps else None
    assert cpu(.4,.8)<1.1<cpu(.8,.8) and cpu(.4,.01) is None
    return dict(quantile=out,cpu_examples=[cpu(.4,.8),cpu(.8,.8),cpu(.4,.01)])


if __name__=='__main__':
    tests=list(family())
    if sys.argv[1:]==['--csv']:
        w=csv.DictWriter(sys.stdout,fieldnames=list(tests[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(tests)
        sys.exit()
    assert len(tests)==1008 and sum(x['limited_primary'] for x in tests)==10
    table,disk,peak=prices()
    estimates=dict(full=budget(2400,n=2304),applicable=budget(1008),primary=budget(336),
                   global_IUT=budget(1),layer_IUT=budget(4),fixed_first=budget(1,1),
                   limited=budget(10,1,limited=True),pilot_price_only=budget(10,1,60,True))
    full=estimates['full']
    assert [full[k] for k in ['minimum','balanced','blocks','arms','starts']]==[2151,2154,184320,552960,774144]
    assert round(full['hours'],4)==391.0283 and round(full['cpu_h'],4)==408.7714
    assert cut(10,.5,.05)==1 and cut(10,.5,.06)==2
    # First balanced size reaching 80% for the single discordant-failure gate only.
    for n in range(1062,10002,6):
        if failure(10,n)['power_if_p10_001']>=.8:
            break
    else:
        raise AssertionError
    estimates['limited_failure_only']=budget(10,1,n,True)
    small=streaming(37,2003,1,.01,True)
    assert small==streaming(37,2003,89,.01)
    stress=streaming(2304,257,7,.05/2400,True)
    assert stress==streaming(2304,257,31,.05/2400)
    emit(dict(synthetic_boundary=boundary_checks(),positions_reserved=2400,defined=len(tests),unsupported=sum(t['capability']=='unsupported_proxy'
              for t in tests),primary=sum(t['comparison']=='L/P' for t in tests),
              limited=[r for r in tests if r['limited_primary']],counts=Counter(x['load'] for x in tests),
              estimates=estimates,allocated_exit_max_B=disk,observed_rss_sample_max_B=peak,
              upper2150=zero(2400,2150),upper2151=zero(2400,2151),
              ranks_1062={str(p):ranks(1062,p,10) for p in [.5,.95]},
              expanded_index_B=5000000*2304*4,index_draws=5000000*2304*80,
              stream=[small,stress],candidate_runs=0,final_n=None))
