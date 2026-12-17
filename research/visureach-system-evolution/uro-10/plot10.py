"""Small SVG: observed exact whole requests with labeled descriptive medians."""
import json,sys
from html import escape
from pathlib import Path
C=['#354b7c','#00857a','#986100','#a93562']
GRID=[('pss','Peak PSS (MiB)'),('rss','Peak RSS (MiB)'),('cpu','Task CPU (s)'),
      ('disk_peak','Scratch allocated peak (MiB)'),('read_bytes','Storage reads (MiB)'),('write_bytes','Storage writes (MiB)')]
def svg(d):
    r=d['observed']
    text=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 840" role="img">',
          '<title>URO-10 resource frontier on genuine Video-MME #298</title>',
          '<style>text{font:13px system-ui,sans-serif}.h{font-size:20px;font-weight:bold}</style>',
          '<rect width="960" height="840" fill="white"/>',
          '<text class="h" x="25" y="27">Natural #298: full wall seconds vs measured resources</text>',
          f'<text x="25" y="50">Exact whole-request receipts: {d["completed_verified"]}/8; {"both orders" if d["full_reverse_complete"] else "incomplete reverse contrast"}</text>']
    if not r:return '\n'.join(text+['</svg>'])+'\n'
    max_y=max(z['wall'] for z in r.values())*1.13
    for i,(k,label) in enumerate(GRID):
        x=25+475*(i%2);y=77+205*(i//2)
        max_x=max([1]+[z[k]*1.1 for z in r.values() if z[k] is not None])
        text += [f'<rect x="{x}" y="{y}" width="420" height="145" fill="#f2f5f7"/>',
                 f'<text x="{x}" y="{y+167}">{escape(label)} (0 – {max_x:.1f})</text>',
                 f'<text x="{x+6}" y="{y+16}">{max_y:.1f} s</text>']
        for j,(a,z) in enumerate(r.items()):
            if z[k] is None:continue
            px=x+13+395*z[k]/max_x;py=y+143-130*z['wall']/max_y
            text.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="6" fill="{C[j]}"><title>{escape(a)}: {z[k]:.2f}, {z["wall"]:.2f}s</title></circle>')
    for j,(a,z) in enumerate(r.items()):
        x=25+j*230
        text.append(f'<circle cx="{x+5}" cy="705" r="5" fill="{C[j]}"/><text x="{x+16}" y="709">{escape(a)} ({z["n"]} runs)</text>')
    for i,p in enumerate(d['pairs']):
        r=p.get('memory_tradeoff_s_per_gib')
        q='not stable/applicable' if r is None else f'{r:.1f} s per added GiB sampled PSS'
        text.append(f'<text x="25" y="{741+22*i}">{escape(p["a"])} → {escape(p["b"])}: {escape(q)}</text>')
    return '\n'.join(text+['</svg>'])+'\n'
if __name__=='__main__':
    print(svg(json.loads(Path(sys.argv[1]).read_bytes())),end='')
