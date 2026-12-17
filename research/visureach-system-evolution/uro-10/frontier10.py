"""Offline, traceable partial-or-complete #298 resource frontiers. Never infers from a stop."""
import argparse, json
from collections import defaultdict
from pathlib import Path
from statistics import median
from html import escape

SEQ=['joint','U6-A','A2','A2-hot','A2-hot','A2','U6-A','joint']
PAIR=[('joint','U6-A'),('U6-A','A2'),('A2','A2-hot')]
RES=('wall','cpu','pss','rss','uss','disk_peak','read_bytes','write_bytes','rchar','wchar')
MiB=1<<20

def cost(row):
    out=dict(wall=row['wall'],cpu=row['cpu'],disk_peak=row['disk_peak_bytes']/MiB)
    out.update({k:v/MiB if v is not None else None for k,v in row['tree_peak'].items()})
    out.update({k:row['task'][k]/MiB for k in ('read_bytes','write_bytes','rchar','wchar')})
    out.update(analysis_decoded=row['analysis_ffmpeg_decoded'],
        analysis_emitted=row['analysis_ffmpeg_emitted'],proof_decoded=row['independent_verifier_decoded'])
    for name in ('grid','full','dacf','relations','fine','original+verify'):
        stage=[r for r in row['phases'] if r['label']==name]
        assert stage
        for unit in ('wall','cpu'):
            out[name+'_'+unit]=sum(q[unit] for q in stage)
    return out

def calc(rows):
    assert [row['arm']for row in rows]==SEQ[:len(rows)]
    assert all(q['i']==i and q['case']=='298' for i,q in enumerate(rows))
    bounds=[(r.get('start_ns'),r.get('end_ns'))for r in rows]
    assert all(a1 is None or b0 is None or a1<=b0 for (a0,a1),(b0,b1) in zip(bounds,bounds[1:]))
    verified=[r for r in rows if r['status']=='complete' and r['matches_frozen']]
    assert all(r['full_verified'] and r['frames']==1156 and r['full_counts']['relation_roots']==3818
               and r['full_counts']['dacf_edges']==1155 and r['full_counts']['evolution_records']==236
               for r in verified)
    assert not verified or all(r['seals']==verified[0]['seals'] and r['input_clock_sha']==verified[0]['input_clock_sha'] for r in verified)
    measures=defaultdict(list)
    a_cost={}
    for r in verified:
        vals=cost(r)
        a_cost[r['i']]=vals
        measures[r['arm']].append(vals)
    def middle(rows):
        return {k:median(r[k] for r in rows) if all(r[k] is not None for r in rows) else None for k in rows[0]}
    medians={k:dict(n=len(s),**middle(s)) for k,s in measures.items()}
    def pair_report(a,b):
        i,j=SEQ.index(a),SEQ.index(b); p=[a_cost.get(x) for x in (i,j,7-i,7-j)]
        traces=[]
        for x,y in (p[:2],p[2:]):
            if x is None or y is None:continue
            traces.append(dict(saved_wall_s=x['wall']-y['wall'],
                relative_saved_pct=(1-y['wall']/x['wall'])*100,
                actual_pss_delta_mib=None if x['pss'] is None or y['pss'] is None else y['pss']-x['pss'],
                original_unchanged=x['proof_decoded']>0 and y['proof_decoded']>0))
        if len(traces)!=2:return dict(a=a,b=b,matched_pairs=len(traces),traces=traces,interpretation='not a completed reverse contrast')
        ps=[r['actual_pss_delta_mib'] for r in traces]
        ds=[r['saved_wall_s'] for r in traces]
        perc=[r['relative_saved_pct'] for r in traces]
        ok=(all(x is not None and x>0 for x in ps) and median(ps)>=8. and min(perc)>0 and median(perc)>=2.)
        return dict(a=a,b=b,matched_pairs=2,traces=traces,median_saved_s=median(ds),
            median_saved_pct=median(perc),memory_tradeoff_s_per_gib=median(ds)*1024/median(ps) if ok else None,
            interpretation='descriptive even if both directions agree')
    # Pareto only for a complete two-repeat reverse contrast; report z
    # dimensions separately and do not use arbitrary weights.
    is_full=len(verified)==8 and len(rows)==8
    frontier={}
    if is_full:
        for k in ('pss','rss','cpu','disk_peak','read_bytes','write_bytes'):
            if all(q[k] is not None for q in medians.values()):
                frontier[k]=[name for name,x in medians.items() if not any(
                  b['wall']<=x['wall'] and b[k]<=x[k] and (b['wall']<x['wall'] or b[k]<x[k])
                  for b in medians.values())]
    return dict(matrix=['#298 exact frozen natural source serial same-host'],
        completed_verified=len(verified),full_reverse_complete=is_full,observed=medians,
        pairs=[pair_report(*r)for r in PAIR],pareto=frontier,
        blocked_or_censored=[dict(arm=r['arm'],state=r['status'],reason=r.get('cause'),stage=r['stage'])for r in rows if r not in verified])

def main():
    p=argparse.ArgumentParser();p.add_argument('rows',type=Path)
    p.add_argument('--dest',type=Path)
    a=p.parse_args()
    d=calc([json.loads(r) for r in a.rows.read_text().splitlines()])
    s=json.dumps(d,indent=2,allow_nan=False)+'\n'
    if a.dest:a.dest.write_text(s)
    else:print(s,end='')
if __name__=='__main__':main()
