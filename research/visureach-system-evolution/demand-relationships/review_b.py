"""Offline audit of redacted comparison and observation summaries."""
from pathlib import Path
import json
from compare import SCHEDULE

D=Path(__file__).resolve().parent/'results'


def rows(name):
    return list(map(json.loads,(D/name).read_bytes().splitlines()))


def check():
    header,*rounds=rows('trajectory.jsonl')
    assert header['full']['published_roots']==93 and header['full']['E']==52
    assert [(*r['bounds'],r['channel']) for r in rounds]==SCHEDULE
    seen={}
    for i,r in enumerate(rounds,1):
        assert r['full_sha']==r['scoped_sha']==r['lazy_sha'] and r['exact']
        m=r['lazy']
        prior=seen.setdefault(r['channel'],set())
        keys=set(map(tuple,m['roots']))
        assert keys-prior==set(map(tuple,m['new']))
        assert len(keys&prior)==m['reused']
        assert m['round']==i and len(m['origin_rounds'])==len(keys)
        assert m['evidence']=='NOT_OBSERVED' and m['outside']=='NOT_COMPUTED'
        assert set(map(tuple,m['competition']))<=keys
        if r['channel']=='E':
            assert m['support']==sorted({n for a,b in keys for n in range(a,b+1)})
        prior.update(keys)
    assert rounds[0]['rows']==28 and rounds[2]['lazy']['emitted']==0
    assert rounds[5]['lazy']['status']=='NOT_FOUND'
    assert rounds[6]['rows']==1 and rounds[7]['rows']==3
    full,demand,short=rows('proof.jsonl')
    assert full['seals']==demand['seals'] and len(full['seals'])==2
    assert short['seals']==full['seals'][:1]
    assert short['verdicts']==['UNKNOWN']*3
    assert full['verdicts']==demand['verdicts']==['SUPPORTED','CONTRADICTED','UNKNOWN']
    print('12 three-way comparisons, 3 independent observation controls')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    check()
