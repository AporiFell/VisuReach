"""Paired full-path precision screen, read-only."""
import json
import math
from pathlib import Path
from statistics import correlation, mean, median, stdev
import sys


def rows(path):
    info = json.loads((path/'run.json').read_text())
    data = [json.loads(line) for line in (path/'rows.jsonl').read_text().splitlines()]
    if not __debug__:
        raise RuntimeError('Assertions required')
    # Preserve failures. Only the initial post-stop blank-line parser error may
    # be rescored, on the original journals and frames, without invoking MCP.
    from direct import verify
    if any('failure' in r for r in data):
        assert path.name=='aa'
        for r in data:
            assert 'json.decoder.JSONDecodeError' in r['failure'] and 'journal).read_text()' in r['failure']
        print('development only: post-stop reader errors',len(data),'rechecked offline')
    for r in data:
        verify(path/f"{r['pair']:02d}-{r['code']}",r,info['lock'],path.parent/'media/H1.mkv')
    assert [(r['pair'],r['code'],r['tier']) for r in data]==[
        (i,c,t) for i,s in enumerate(info['order'],1) for c in s for t in ('empty','restart')]
    assert len({(r['source'],r['png'],r['attachment'],r['rgb']) for r in data})==1
    return data


def pilot(path):
    data = rows(path)
    assert [r['code'] for r in data if r['tier']=='empty']==list('12212112'*2)
    n = 0 if any("failure" in r for r in data) else 12
    for t in ('empty','restart'):
        a,b = [[r['total_ms'] for r in data if r['tier']==t and r['code']==c] for c in '12']
        assert len(a)==len(b)==8
        ds = [y-x for x,y in zip(a,b)]
        half = 2.365*stdev(ds)/math.sqrt(8)
        need = max(12,2*math.ceil(math.pi/4*(3.04*stdev(ds)/50)**2))
        gap = median(b)-median(a)
        ok = not any('failure' in r for r in data) and abs(gap)<50 and abs(mean(ds))+half<50 and need<=24
        print(t,'median gap, mean, sd, CI, n, eligible',gap,mean(ds),stdev(ds),
              (mean(ds)-half,mean(ds)+half),need,ok)
        n = max(n,need) if ok and n else 0
    return n


def deep(path,r):
    logs = [json.loads(line) for line in (path/f"{r['pair']:02d}-d"/(r['tier']+'.probe')).read_text().splitlines()]
    log = logs.pop()['node']
    def events(k):
        return [e for e in log if e[0]==k]
    def span(e):
        return e[2]-e[1]
    def one(k):
        e, = events(k)
        return e
    preload = one('preload')
    loads = events('load')
    req,resp = events('request'),events('response')
    assert [e[2] for e in req]==[e[3] for e in resp]==list(range(1,7))
    assert {'index.js','mcp_stdio.js','integration.js'}<={e[3] for e in loads}
    assert not any('evidence.py' in e[3] for e in loads)
    children = events('child')
    assert all(e[4]==0 for e in children)
    empty = r['tier']=='empty'
    assert [c[3] for c in children]==(['index_video.py','ffprobe','ffmpeg','ffmpeg'] if empty
                                       else ['ffprobe','ffmpeg'])
    t = r['t0']*1000
    img = one('base64')
    assert all(a[1] <= b[1] <= b[2] for a,b in zip(req,resp))
    assert all(resp[i][2] <= req[i+1][1] for i in range(5))
    assert t < preload[1] < req[0][1] < img[1] < resp[4][2] <= t+r['image_ms']+.01
    out = dict(launch_to_node=preload[1]-preload[2]-t,bootstrap=preload[3],
               preload_to_first_parse=req[0][1]-preload[1],load_span=loads[-1][2]-loads[0][1],
               loaders=sum(map(span,loads)),mcp_dispatch=resp[0][1]-req[0][1],
               timeline=span(children[-(3 if empty else 2)]),verify_decode=span(children[-1]),
               base64=span(img),json=span(resp[4]),return_to_client=t+r['image_ms']-resp[4][2])
    if empty:
        p, = logs
        assert p['script']=='index_video.py' and p['modules']==['PIL','cv2','numpy','resumable']
        assert [e[0] for e in p['python']]==['ffprobe','frames','ffmpeg']
        assert all(e[3]==0 for e in p['python'])
        stream,frames,scan = p['python']
        out.update(index=span(children[0]),before_probe=stream[1]-children[0][1],
                   probe=span(stream),frame_clock=span(frames),scan=span(scan),
                   decode=span(children[-2]),after_decode_to_base64=img[1]-children[-2][2])
    else:
        assert not logs
    return out


def summarize(path):
    data = rows(path)
    if path.name=='profile':
        assert [r['code'] for r in data if r['tier']=='empty']==list('bwdbdwwbdwdbdbwdwb')
    print(path.name, len(data),data[0]['png'],data[0]['attachment'])
    print('totals',*[sum(r[k] for r in data) for k in ('total_ms','cpu_ms','tools')],max(r['rss_kib'] for r in data))
    def stats(seq):
        return [round(f(seq),3) for f in (min,median,max)]
    def throttle(r):
        def get(v):
            return dict(line.split() for line in r[v]['cpu'].splitlines())
        return (int(get('post')['throttled_usec'])-int(get('pre')['throttled_usec']))/1000
    for k,fn in [('load',lambda r:r['pre']['load'][0]),('sched_ms',lambda r:r['sched'][1]/1e6),
                 ('throttle_ms',throttle),('voluntary',lambda r:r['voluntary']),
                 ('involuntary',lambda r:r['involuntary']),('cgroup_MiB',lambda r:int(r['post']['bytes'])/2**20)]:
        try:
            print(k,stats([fn(r) for r in data]))
        except (TypeError, AttributeError, KeyError):
            print(k, 'unavailable')
    print('memory event snapshots',len({r[k]['memory'] for r in data for k in ('pre','post')}))
    for t in ('empty','restart'):
        groups = {}
        for code in ('12' if path.name=='aa' else 'bwd' if path.name=='profile' else '1C'):
            group = [r for r in data if r['tier']==t and r['code']==code]
            groups[code] = group
            print(t, code, 'image proof total CPU RSS bytes spawn init discover open goal image verify')
            fields = ['image_ms','proof_ms','total_ms','cpu_ms','rss_kib','cache_bytes','spawn','initialize','discover']
            print(*[round(median(r[k] for r in group),3) for k in fields],
                  *[round(median(r['trace'][j]['elapsed'] for r in group),3) for j in range(4)])
            print('total',stats([r['total_ms'] for r in group]))
            if code=='d':
                details = [deep(path,r) for r in group]
                print({k:round(median(x[k] for x in details),4) for k in details[0]})
        print(list(zip(*[[r['total_ms'] for r in group] for group in groups.values()])))
        for k,v in groups.items():
            for j,u in groups.items():
                if k==j: break
                ds = [a['total_ms']-b['total_ms'] for a,b in zip(v,u)]
                print(k+'-'+j,stats(ds),'mean sd',round(mean(ds),3),round(stdev(ds),3))
                if path.name!='profile':
                    for position in (0,1):
                        sub = [d for r,d in zip(v,ds) if r['position']==position]
                        print(k,'position',position,stats(sub),round(mean(sub),3))
                    print('open differences',stats([a['trace'][0]['elapsed']-b['trace'][0]['elapsed'] for a,b in zip(v,u)]))
                    cpu = [a['cpu_ms']-b['cpu_ms'] for a,b in zip(v,u)]
                    print('wall/CPU r',round(correlation(ds,cpu),4))
                    print('CPU differences',stats([a['cpu_ms']-b['cpu_ms'] for a,b in zip(v,u)]))



def published():
    """Recompute from public Markdown tables only. No private fixtures or product imports."""
    if not __debug__:
        raise RuntimeError('Assertions required')
    docs = Path(__file__).resolve().parents[3]/'docs/research/visureach-system-evolution'

    def table(name):
        for line in (docs/name).read_text().splitlines():
            if line.startswith('| '):
                yield [c.strip() for c in line.strip('|').split('|')]

    def columns(items):
        return list(zip(*(map(float,item.split('/')) for item in items),strict=True))

    seen = 0
    for row in table('phase-7/results.md'):
        if len(row)!=8 or row[0].split('-')[0] not in ('direct','stop','full'):
            continue
        a,b = columns(row[1:5])
        delta = median(b)-median(a)
        wins = sum(x>y for x,y in zip(a,b))
        assert wins==int(row[5][0]) and round(-100*delta/median(a),2)==float(row[6][:-1])
        print(row[0],median(a),median(b),round(delta,3),wins)
        seen += 1
    assert seen==6
    aa = [r for r in table('phase-8/aa-repeatability.md') if r[0].isdigit()]
    assert [r[1] for r in aa]==['12','21','21','12']*2
    for i in (2,3):
        a,b = columns(r[i] for r in aa)
        ds = [round(y-x,2) for x,y in zip(a,b)]
        print('AA',i,'gap, paired median, mean, SD, required, CPU correlation',
              median(b)-median(a),median(ds),mean(ds),stdev(ds),
              max(12,2*math.ceil(math.pi/4*(3.04*stdev(ds)/50)**2)),
              correlation(ds,[float(r[i+3]) for r in aa]))
    profile = [r for r in table('phase-8/direct-path-decomposition.md') if r[0].isdigit()]
    assert [r[1] for r in profile]==['bwd','bdw','wbd','wdb','dbw','dwb']
    for i in (2,3):
        b,w,d = columns(r[i] for r in profile)
        print('profile',i,'paired medians w-b d-b d-w',
              *[round(median(x-y for x,y in zip(l,r)),3) for l,r in ((w,b),(d,b),(d,w))])


if __name__=='__main__':
    if sys.argv[1:]==['--published']:
        published()
        sys.exit(0)
    print('A/C pairs permitted',pilot(Path(sys.argv[1])/'aa'))
    for name in ('aa','profile','ac'):
        p = Path(sys.argv[1])/name
        if p.exists():
            summarize(p)
