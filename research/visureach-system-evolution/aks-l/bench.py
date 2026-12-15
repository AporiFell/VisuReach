"""AKS-L / LAB-0. Synthetic paired-world generator + oracle consistency checks.
No locator, language model, product invocation or BM03 comparison.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import zlib

from PIL import Image, ImageDraw, ImageColor

W,H,N=176,112,48
ROLES=('contact_0','contact_1','route','before','after')
COLORS=['#e88945','#8de0d4','#a991fc','#efa8be','#e1d067','#88bb73']
HYPOTHESES=('port_0','port_1','external')
# label, route, activated ports, visible gate?, nuisance permutation
WORLDS=[
    ('base0',0,(1,1),True,False), ('base1',1,(1,1),True,False),
    ('other',2,(1,1),True,False), ('noise',0,(1,1),True,True),
    ('cut0',0,(0,1),True,False), ('cut1',1,(1,0),True,False),
    ('mask0',0,(1,1),False,False), ('mask1',1,(1,1),False,False),
    ('maskX',2,(1,1),False,False)]


def js(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def geometry(seed):
    rng=random.Random(seed)
    base=90000 if seed%2 else 1000
    t=rng.randint(3,19)*base
    pts=[]
    for i in range(N):
        pts.append(t)
        t+=rng.choice([17,23,41,58,72,120,236])*(base//1000)
    cells=[(34,28),(140,28),(34,77),(140,77)]
    rng.shuffle(cells)
    anchors=[(x+rng.randint(-9,9),y+rng.randint(-5,5)) for x,y in cells]
    keys=rng.sample(COLORS,5)
    target=rng.randrange(2)
    # Staggered contacts, variable delays, two decoy-compatible cycles.
    cycles=[]
    for i in (0,24):
        at=rng.sample(range(i+3,i+11),2)
        gate=i+rng.randrange(12,15)
        effect=i+rng.randrange(17,21)
        cycles.append(at+[gate,effect-1,effect])
    return dict(time_base=[1,base],pts=pts,anchors=anchors,keys=keys,target=target,
                cycles=cycles,size=[6,10,14][seed%3],drift=1+seed%4)


def render(scene,world):
    _,route,pressed,shown,interfere=world
    target,keys,size=scene['target'],scene['keys'],scene['size']
    event=scene['cycles'][target]
    output=bool(route==2 or pressed[route])
    truth=[]
    frames=[]
    for i in range(N):
        cycle=i//24
        pulse=scene['cycles'][cycle]
        focus=cycle==target
        marker=keys[3 if focus else 4]
        active=pressed if focus else (1,1)
        selected=route if focus else 1
        lamp=output if focus else True
        im=Image.new('RGB',(W,H),'#171d29')
        d=ImageDraw.Draw(im)
        # Moving, high-contrast, never in any witness rectangle.
        phase=(i*13+(38 if interfere else 0))%94
        d.rectangle([71,phase,105,min(H-1,phase+17)],fill='#f4f5ed' if i%2 else '#505b79')
        d.rectangle([4,100,W-5,108],fill=marker)
        # Two lookalike movers cross in an irrelevant band.
        for x in ((i*9)%155,155-(i*9)%155):
            d.rectangle([x,48,x+14,54],fill='#cfb995')
        for j,(x,y) in enumerate(scene['anchors']):
            x+=((i//scene['drift'])%5)-2
            box=[x-size//2,y-size//2,size,size]
            x0,y0,s,_=box
            r=[x0,y0,x0+s-1,y0+s-1]
            d.rectangle([x0-3,y0-3,x0+s+2,y0+s+2],fill='#414d63')
            if j<2:
                d.rectangle([x0-3,y0-3,x0+s+2,y0-1],fill=keys[j])
                value='#242a36' if i!=pulse[j] else ('#ffffff' if active[j] else '#a0a7b1')
            elif j==2:
                value='#242a36'
                if i==pulse[2]:
                    value=keys[selected] if shown or not focus else '#676767'
            else:
                value='#f3fc7d' if lamp and i in (pulse[4],pulse[4]+1) else '#172531'
                d.rectangle([x0-3,y0-3,x0+s+2,y0-1],fill='#f3fc7d')
            d.rectangle(r,fill=value)
            if j<2:
                d.line([x0,y0,x0+s-1,y0],fill=keys[j])
            if j==3 and i in (pulse[3],pulse[4]):
                # Visible read strobe gives the off/no-transition case an
                # observable temporal reference without revealing the route.
                d.rectangle([x0,y0,x0+1,y0+1],fill='#f0a2ff' if i==pulse[3] else '#6bb7fa')
            if focus and j==2 and not shown and i==pulse[2]:
                d.line([x0,y0,x0+s-1,y0+s-1],fill='#181818')
            for k,frame in enumerate(event):
                if i==frame and j==min(k,3):
                    truth.append(dict(slot=ROLES[k],pts=scene['pts'][i],native_xywh=box))
        frames.append(im.tobytes())
    assert len(truth)==5
    meta=dict(shape=[N,H,W,3],encoding='RGB24',time_base=scene['time_base'],pts=scene['pts'])
    raw=b''.join(frames)
    source=sha(js(meta).encode()+b'\n'+raw)
    # Frozen structured query: no seed, route, target frame index, box or answer.
    query=dict(schema='circuit-0',episode_key=keys[3],port_keys=keys[:2],
               external_key=keys[2],slots=ROLES,budget=dict(roots=6,boxes=6,area_each=400))
    obs=dict(**meta,source_sha256=source,query=query)
    oracle=dict(witnesses=truth,visible_hypotheses=[HYPOTHESES[route]] if shown else list(HYPOTHESES),
                effect=output,route_identifiable=shown)
    return obs,oracle,frames,raw


def verify_pixels(obs,truth,frames,world):
    # Read at oracle coordinates only: not a search or a localization result.
    _,route,pressed,shown,_=world
    query=obs['query']
    colors=query['port_keys']+[query['external_key']]
    def rgb(value):
        return ImageColor.getrgb(value)
    for witness in truth['witnesses']:
        k=ROLES.index(witness['slot'])
        i=obs['pts'].index(witness['pts'])
        im=Image.frombytes('RGB',(W,H),frames[i])
        x,y,w,h=witness['native_xywh']
        px=im.getpixel((x+w//2,y+h//2))
        assert im.getpixel((6,103))==rgb(query['episode_key'])
        if k<2:
            assert im.getpixel((x,y))==rgb(colors[k])
            assert px==rgb('#ffffff' if pressed[k] else '#a0a7b1')
        elif k==2:
            assert px==(rgb(colors[route]) if shown else rgb('#181818'))
        else:
            assert im.getpixel((x,y))==rgb('#f0a2ff' if k==3 else '#6bb7fa')
            assert px==rgb('#f3fc7d' if k==4 and truth['effect'] else '#172531')


def iou(a,b):
    x,y,w,h=a
    u,v,r,s=b
    inter=max(0,min(x+w,u+r)-max(x,u))*max(0,min(y+h,v+s)-max(y,v))
    return inter/(w*h+r*s-inter)


def check_localization(obs,oracle,proposals):
    """Future metric plumbing only. A proposal is not a delivered evidence receipt."""
    b=obs['query']['budget']
    assert len(proposals)<=b['boxes'] and len({p['pts'] for p in proposals})<=b['roots']
    hits=set()
    for p in proposals:
        assert p['source_sha256']==obs['source_sha256'] and p['time_base']==obs['time_base']
        assert type(p['pts']) is int and p['pts'] in obs['pts'] and p['slot'] in ROLES
        x,y,w,h=p['native_xywh']
        assert all(type(v) is int for v in (x,y,w,h))
        assert 0<=x<x+w<=W and 0<=y<y+h<=H and w*h<=b['area_each']
        for truth in oracle['witnesses']:
            if (p['slot'],p['pts'])==(truth['slot'],truth['pts']) and iou(p['native_xywh'],truth['native_xywh'])>=.5:
                hits.add(p['slot'])
    return dict(hit_slots=sorted(hits),complete=len(hits)==5,both_ports=set(ROLES[:2])<=hits)


def selfcheck(obs,oracle):
    ps=[dict(**t,source_sha256=obs['source_sha256'],time_base=obs['time_base']) for t in oracle['witnesses']]
    assert check_localization(obs,oracle,ps)['complete']
    assert not check_localization(obs,oracle,[p for p in ps if p['slot']!='contact_1'])['both_ports']
    assert not check_localization(obs,oracle,ps[:-1]+[ps[0]])['complete']
    wrong=dict(ps[0],native_xywh=[82,40,4,4])
    assert not check_localization(obs,oracle,[wrong])['hit_slots']
    for invalid in ([dict(ps[0],pts=-1)], [dict(ps[0],source_sha256='wrong')],
                    [dict(ps[0],time_base=[1,3])],[dict(ps[0],native_xywh=[0,0,W,H])], ps+ps):
        try:
            check_localization(obs,oracle,invalid)
        except AssertionError:
            continue
        raise AssertionError('invalid proposal accepted')


def generate(out=None):
    if not __debug__:
        raise RuntimeError('enable assertions')
    if out:
        out.mkdir(mode=0o700)
        (out/'input').mkdir()
        (out/'oracle').mkdir()
    summary=[]
    known=set()
    strata=Counter()
    for seed in range(101,117):
        split='dev' if seed<=108 else 'reserve'
        scene=geometry(seed)
        pts=scene['pts']
        assert all(b>a for a,b in zip(pts,pts[1:]))
        assert len({b-a for a,b in zip(pts,pts[1:])})>1
        worlds={}
        family={}
        for world in WORLDS:
            name,route,pressed,shown,_=world
            obs,truth,frames,raw=render(scene,world)
            verify_pixels(obs,truth,frames,world)
            selfcheck(obs,truth)
            key=obs['source_sha256']
            worlds[name]=(key,[sha(b) for b in frames],truth)
            if key not in family:
                assert key not in known
                known.add(key)
                family[key]=dict(oracle=truth,worlds=[],split=split,family=seed)
                strata[split,'answerable' if shown else 'ambiguous']+=1
                if out:
                    root=out/'input'
                    (root/(key+'.rgb.z')).write_bytes(zlib.compress(raw,6))
                    (root/(key+'.json')).write_text(js(obs)+'\n')
                    assert zlib.decompress((root/(key+'.rgb.z')).read_bytes())==raw
            assert family[key]['oracle']==truth
            family[key]['worlds'].append(dict(name=name,route=route,pressed=pressed))
        assert len(family)==7 and len({worlds[x][0] for x in ('mask0','mask1','maskX')})==1
        a,b,g,pre,p=scene['cycles'][scene['target']]
        def delta(x,y):
            return {i for i,(h,k) in enumerate(zip(worlds[x][1],worlds[y][1])) if h!=k}
        assert delta('base0','base1')==delta('base0','other')=={g}
        assert delta('base0','cut0')=={a,p,p+1}
        assert delta('base1','cut1')=={b,p,p+1}
        assert worlds['noise'][2]==worlds['base0'][2] and len(delta('base0','noise'))==N
        assert not worlds['cut0'][2]['effect'] and not worlds['cut1'][2]['effect']
        assert not worlds['mask0'][2]['route_identifiable']
        for key,label in family.items():
            if out:
                (out/'oracle'/(key+'.json')).write_text(js(label)+'\n')
        summary.append(dict(seed=seed,split=split,roi_side=scene['size'],base=scene['time_base'],
                            sources={k:v[0] for k,v in worlds.items()},
                            oracle_sha256=sha(js(family).encode())))
    assert len(known)==112
    return dict(families=len(summary),latent_worlds=len(summary)*len(WORLDS),distinct_inputs=len(known),
                strata={'/'.join(k):v for k,v in strata.items()},frames_per_input=N,
                no_locator_executed=True,manifest=summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--emit',type=Path)
    parser.add_argument('--freeze',type=Path)
    args=parser.parse_args()
    report=generate(args.emit)
    if args.freeze:
        with args.freeze.open('x') as f:
            f.write(json.dumps(report,indent=2)+'\n')
    else:
        assert report==json.loads(Path(__file__).with_name('manifest.json').read_text())
    print(js({k:v for k,v in report.items() if k!='manifest'}))
