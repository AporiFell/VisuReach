"""Paired full-path precision screen, read-only."""
import json
import math
from pathlib import Path
from statistics import mean, median, stdev
import sys


def rows(path):
    info = json.loads((path/'run.json').read_text())
    data = [json.loads(line) for line in (path/'rows.jsonl').read_text().splitlines()]
    assert __debug__
    # Preserve failures. Only the initial post-stop blank-line parser error may
    # be rescored, on the original journals and frames, without invoking MCP.
    if any('failure' in r for r in data):
        from direct import verify
        assert path.name=='aa'
        for r in data:
            assert 'json.decoder.JSONDecodeError' in r['failure'] and 'journal).read_text()' in r['failure']
            verify(path/f"{r['pair']:02d}-{r['code']}",r,info['lock'],path.parent/'media/H1.mkv')
        print('development only: post-stop reader errors',len(data),'rechecked offline')
    assert [(r['pair'],r['code'],r['tier']) for r in data]==[
        (i,c,t) for i,s in enumerate(info['order'],1) for c in s for t in ('empty','restart')]
    assert len({(r['source'],r['png'],r['attachment'],r['rgb']) for r in data})==1
    return data


def pilot(path):
    data = rows(path)
    n = 0 if any("failure" in r for r in data) else 12
    for t in ('empty','restart'):
        a,b = [[r['total_ms'] for r in data if r['tier']==t and r['code']==c] for c in '12']
        assert len(a)==len(b)==8
        ds = [y-x for x,y in zip(a,b)]
        half = 2.365*stdev(ds)/math.sqrt(8)
        need = max(12,2*math.ceil(math.pi/4*(3.04*stdev(ds)/50)**2))
        gap = median(b)-median(a)
        ok = abs(gap)<50 and abs(mean(ds))+half<50 and need<=24
        print(t,'median gap, mean, sd, CI, n, eligible',gap,mean(ds),stdev(ds),
              (mean(ds)-half,mean(ds)+half),need,ok)
        n = max(n,need) if ok and n else 0
    return n


if __name__=='__main__':
    print('A/C pairs permitted',pilot(Path(sys.argv[1])/'aa'))
