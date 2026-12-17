"""Read only public rows for correctness checks, descriptive frontiers, and plots."""
from collections import defaultdict
from html import escape
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
ARMS=['U5','U6-A','A-1','A-2','A-4','A-2+hot','A-4+hot']
PAIRS=[('U5','U6-A'),('A-1','A-2'),('A-2','A-4'),('A-2','A-2+hot'),('A-4','A-4+hot'),('A-2+hot','A-4+hot')]
ABI_GIB=1<<30
MIB=1<<20

def read(path):
    return [json.loads(x) for x in path.read_bytes().splitlines()]

def measure(r):
    out={k:r[k] for k in ('wall','cpu','monitor','threads','decoded','emitted','verification_decode')}
    out.update({k:r[k]/MIB for k in ('pss','rss','uss','disk_peak')})
    out.update({k:r['task'][k]/MIB for k in ('rchar','wchar','read_bytes','write_bytes','cancelled_write_bytes')})
    out['clip_requests_per_min']=60/r['wall']
    out['host_steal_s']=r['after']['cpu_steal']-r['before']['cpu_steal']
    return out

def check(rows):
    assert [r['i'] for r in rows]==list(range(14))
    assert [r['arm'] for r in rows]==ARMS+list(reversed(ARMS))
    assert len({r['input_sha'] for r in rows})==len({r['clock_sha'] for r in rows})==1
    for a,b in zip(rows,rows[1:]):assert a['ended']<=b['started'], 'timing overlap'
    for r in rows:
        assert r['status']=='complete' and r['matches'] and r['seals']==rows[0]['seals']
        assert r['frames']==72 and r['counts']['full_windows']==6 and r['counts']['evolution_records']==104
        assert r['pages']['pairs_planned']==r['pages']['pairs_done']==126 and r['pages']['closed']
        assert r['pages']['spatial_windows_done']==6
        assert r['counts']['dacf_edges']==71 and r['verified']==1
        assert r['seek_attempts']==r['seek_passes']==1 and r['verification_decode']>0
        assert r['worker']=='1,2,3,4' and r['sampler']==[0]
        if r['arm'].startswith('A-'):
            q=r['d1']['results']
            assert q['joined']==1 and q['submitted']==q['consumed']==6 and not q['bytes']
            assert q['active_peak']<=q['slots']==int(r['arm'][2])
        assert r['emitted']==rows[0]['emitted']-72*int('+hot' in r['arm'])
        assert r['decoded']==rows[0]['decoded']-72*int('+hot' in r['arm'])

def collect(rows):
    grouped=defaultdict(list)
    for r in rows:grouped[r['arm']].append(measure(r))
    def med(rs):return {k:median(t[k]for t in rs) for k in rs[0]}
    medians={arm:med(rr) for arm,rr in grouped.items()}
    costs=('wall','cpu','pss','rss','disk_peak','read_bytes','write_bytes')
    def better(a,b,ks):
        return all(a[k]<=b[k] for k in ks) and any(a[k]<b[k]for k in ks)
    def frontier(ks):
        return [name for name,r in medians.items() if not any(better(s,r,ks)for s in medians.values())]
    contrasts=[]
    for aa,bb in PAIRS:
        a,b=medians[aa],medians[bb]
        saves=[x['wall']-y['wall'] for x,y in zip(grouped[aa],grouped[bb])]
        incr=(b['pss']-a['pss'])/1024
        saved=median(saves)
        rounds=[x['pss']-y['pss']for x,y in zip(grouped[bb],grouped[aa])]
        # Flag rates only when both changes have the same sign twice and are not tiny.
        weight=all((x>0)==(saves[0]>0) for x in saves) and all(x>0 for x in rounds)
        measure_rate=weight and abs(saved)/a['wall']>=0.02 and incr>=8/1024
        contrasts.append(dict(baseline=aa,candidate=bb,saved_s=saves,pss_delta_mib=rounds,
            median_relative_saved_pct=100*saved/a['wall'],median_pss_increase_gib=incr,
            seconds_saved_per_extra_gib=saved/incr if measure_rate else None,
            eligibility='2% wall, 8 MiB PSS, consistent signs; descriptive only'))
    return dict(fixture=rows[0]['input_sha'],clock=rows[0]['clock_sha'],medians=medians,
        contrasts=contrasts,pareto={x:frontier(('wall',x))for x in costs if x!='wall'},
        pareto_full=frontier(costs),wall_cpu_rss_pss_disk_units='seconds and MiB')
def scale_plot(d):
    rows=d['medians']; maxrate=max(r['clip_requests_per_min']for r in rows.values())*1.14
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="880" height="448" viewBox="0 0 880 448">',
         '<title>URO-09 window scaling and memory trade-offs</title>',
         '<rect width="880" height="448" fill="white"/>',
         '<style>text{font-family:monospace;font-size:12px}</style>',
         '<text x="24" y="29">Ordered windows: synthetic requests/min</text>',
         '<text x="471" y="29">Adjacent configurations: ms saved per MiB actual PSS</text>',
         '<text x="24" y="409">Per-request serial throughput only; not concurrent natural throughput.  N/A: unstable or too small.</text>',
         '<path d="M70,50 v300 h300" fill="none" stroke="#444"/>']
    for series,color in ((['A-1','A-2','A-4'],'#007b67'),(['A-2+hot','A-4+hot'],'#a83f61')):
        points=[]
        for a in series:
            n=int(a[2]); x=70+100*(n-1)
            v=rows[a]['clip_requests_per_min'];y=350-300*v/maxrate
            points.append(f'{x},{y}')
            svg.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{color}"/><text x="{x-14}" y="{y-10}">{v:.2f}</text>')
        svg.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}"/>')
    for n in (1,2,4):svg.append(f'<text x="{70+100*(n-1)}" y="369">{n}</text>')
    for i,c in enumerate(d['contrasts']):
        r=c['seconds_saved_per_extra_gib']; s='N/A' if r is None else f'{r*1000/1024:+.3f}'
        a,b=c['baseline'],c['candidate']; svg.append(f'<text x="471" y="{68+45*i}">{a} to {b}: {s}</text>')
    svg+=['<text x="24" y="389" fill="#007b67">Cold raster</text><text x="145" y="389" fill="#a83f61">Hot raster</text>','</svg>']
    return '\n'.join(svg)+'\n'

def plot(d):
    colors=('#506c81','#765d91','#707670','#52a276','#007b67','#a83f61','#ae731c')
    panels=(('pss','Sampled PSS (MiB)'),('rss','Sampled RSS (MiB)'),('cpu','CPU (seconds)'),
        ('disk_peak','Scratch allocated peak (MiB)'),('write_bytes','Storage-attributed writes (MiB)'),
        ('read_bytes','Storage-attributed reads (MiB)'))
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="830" viewBox="0 0 960 830">',
       '<title>URO-09 generated mechanism frontier; descriptive medians only</title>',
       '<style>text{font-family:monospace;font-size:12px}.h{font-size:19px;font-weight:700}</style>',
       '<rect width="960" height="830" fill="#fff"/><text x="24" y="32" class="h">Whole-request wall seconds vs resource cost</text>',
       '<text x="24" y="53">72 generated frames, 2 repeats; not natural-video throughput</text>']
    rows=d['medians']; top=max(r['wall'] for r in rows.values())*1.12
    for i,(k,label) in enumerate(panels):
        x0=40+(i%2)*475;y0=80+(i//2)*220
        maxx=max(1.,max(r[k] for r in rows.values())*1.10)
        s+= [f'<path d="M{x0},{y0} v160 h380" fill="none" stroke="#34495e"/>',
              f'<text x="{x0+60}" y="{y0+184}">{escape(label)}, 0–{maxx:.1f}</text>',
              f'<text x="{x0+5}" y="{y0+15}">{top:.1f} s</text>']
        for a,c in zip(ARMS,colors):
            x=x0+380*rows[a][k]/maxx;y=y0+160-160*rows[a]['wall']/top
            s.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{c}"><title>{escape(a)}: {rows[a]["wall"]:.3f}s / {rows[a][k]:.3f}</title></circle>')
    for i,(a,c) in enumerate(zip(ARMS,colors)):
        x=30+i*131
        s.append(f'<circle cx="{x}" cy="790" r="5" fill="{c}"/><text x="{x+9}" y="794">{escape(a)}</text>')
    return '\n'.join([*s,'</svg>'])+'\n'
if __name__=='__main__':
    rows=read(HERE/'results/frontier.jsonl');check(rows);d=collect(rows)
    blob=json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    s=plot(d)
    if '--check' in sys.argv:
        assert (HERE/'results/frontier-summary.json').read_text()==blob and (HERE/'frontier.svg').read_text()==s
        assert (HERE/'scaling.svg').read_text()==scale_plot(d)
    else:
        (HERE/'results/frontier-summary.json').write_text(blob)
        (HERE/'frontier.svg').write_text(s)
        (HERE/'scaling.svg').write_text(scale_plot(d))
    print('14 exact native controls; derived frontiers verified')
