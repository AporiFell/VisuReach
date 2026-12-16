"""Render data-driven SVGs. Axes are independent; no weighted aggregation."""
import argparse
from html import escape
import json
from pathlib import Path

C={"U5":"#535e6b","A":"#2266b2","B":"#ad5d00","C":"#008372"}
MARK={"U5":(-8,-13),"A":(9,-10),"B":(8,18),"C":(7,-12)}
W,H=850,470

def text(s,x,y,v,size=13,fill="#183244",anchor="start",bold=False):
    s.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"'+
             (' font-weight="700"' if bold else '')+f'>{escape(str(v))}</text>')
def header(s,title,sub):
    s.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" font-family="system-ui, sans-serif">')
    s.append(f'<title>{escape(title)}</title><rect width="{W}" height="{H}" fill="#f5f8fa"/>')
    text(s,44,39,title,23,bold=True);text(s,44,65,sub,12,fill="#4b6473")
def line(s,x1,y1,x2,y2,color="#d0dce2"):
    s.append(f'<path d="M {x1:.1f} {y1:.1f} L {x2:.1f} {y2:.1f}" stroke="{color}" fill="none"/>')
def dot(s,x,y,r,color,alpha=1.):
    s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" opacity="{alpha}"/>')
def end(s,path):
    path.write_text("\n".join(s+["</svg>"])+"\n")

def pairs(s,doc,field,title,path):
    header(s,title,"Video-MME #298 • exact-output arms • colored dots: medians • faint dots: individual runs")
    med=doc["medians"]; rows=[r for r in doc["series"] if r["exact"] and r["strategy"] in med]
    if not rows:
        text(s,44,105,"No exact-output pair passed.",18);end(s,path);return
    xs=[r["wall_s"] for r in rows]; ys=[r[field] for r in rows]
    xmin,xmax=min(xs),max(xs); ymin,ymax=min(ys),max(ys)
    dx=max(xmax-xmin,1);dy=max(ymax-ymin,1)
    xmin-=dx*.13;xmax+=dx*.16;ymin=max(0,ymin-dy*.18);ymax+=dy*.17
    lx,rx,top,bot=104,788,96,396
    def fx(x):return lx+(rx-lx)*(x-xmin)/(xmax-xmin)
    def fy(y):return bot-(bot-top)*(y-ymin)/(ymax-ymin)
    for i in range(6):
        u=xmin+(xmax-xmin)*i/5; x=fx(u); line(s,x,top,x,bot);text(s,x,bot+21,f"{u:.0f}",12,anchor="middle")
        u=ymin+(ymax-ymin)*i/5; y=fy(u); line(s,lx,y,rx,y);text(s,lx-10,y+4,f"{u:.0f}",12,anchor="end")
    line(s,lx,top,lx,bot,"#53717f");line(s,lx,bot,rx,bot,"#53717f")
    for r in rows:dot(s,fx(r["wall_s"]),fy(r[field]),4,C[r["strategy"]],.35)
    for k,r in med.items():
        x,y=fx(r["wall_s"]),fy(r[field]);dot(s,x,y,7,C[k])
        a,b=MARK[k];text(s,x+a,y+b,k,14,fill=C[k],bold=True)
    text(s,(lx+rx)/2,447,"Complete request wall time (s; lower is better)",13,anchor="middle")
    end(s,path)
def total(s,d,p):
    header(s,"Total resource profile: seven independent axes",
           "Median ratio to U5 (1.0). No scores, no weighting. Storage attribution is platform-dependent.")
    fields=[("wall_s","Wall"),("cpu_s","CPU"),("pss_mib","PSS"),("rss_mib","RSS"),("read_mib","Reads"),("write_mib","Writes"),("temp_alloc_mib","Temp peak")]
    med=d["medians"]; base=med.get("U5")
    if not base:
        text(s,44,105,"No eligible U5 median.",18);end(s,p);return
    vals=[r[k]/base[k] for r in med.values() for k,_ in fields if base[k]]
    maxv=max(1.15,max(vals,default=1)*1.08)
    ox,ww=213,555
    for i in range(6):
        val=maxv*i/5;x=ox+ww*i/5
        line(s,x,106,x,416);text(s,x,439,f"{val:.2f}",11,anchor="middle")
    xx=ox+ww/maxv
    line(s,xx,99,xx,416,"#516e7c")
    for i,(k,l) in enumerate(fields):
        y=114+i*43;text(s,44,y+11,l,14,bold=True);line(s,ox,y+19,ox+ww,y+19)
        for j,(arm,r) in enumerate(med.items()):
            yy=y+j*8
            if base[k]:
                width=ww*r[k]/base[k]/maxv
                s.append(f'<rect x="{ox}" y="{yy:.1f}" width="{width:.1f}" height="5" fill="{C[arm]}"/>')
    for j,arm in enumerate(med):
        dot(s,470+j*67,83,5,C[arm]);text(s,480+j*67,87,arm,13,fill=C[arm],bold=True)
    end(s,p)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("input",type=Path);p.add_argument("directory",type=Path);a=p.parse_args()
    d=json.loads(a.input.read_bytes());a.directory.mkdir(exist_ok=True,parents=True)
    for field,label,name in [("pss_mib","Wall time vs sampled tree PSS (MiB)","memory"),
        ("cpu_s","Wall time vs waited task CPU (s)","cpu"),("read_mib","Wall time vs process storage reads (MiB)","io-read"),
        ("write_mib","Wall time vs process storage writes (MiB)","io")]:
        pairs([],d,field,label,a.directory/(name+".svg"))
    total([],d,a.directory/"total.svg")
