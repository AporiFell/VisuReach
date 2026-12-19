"""VFR with two different tail cadences. Fresh processes include all retries."""
from controls04 import fixture
from validate04 import Path, TemporaryDirectory, SOURCES, json, run


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for seconds in (7,11):
            case = 'VFR'+str(seconds)
            fixture(root/(case+'.mp4'),'libx264',('-vf',"select='not(eq(mod(n,7),3))'"),
                    duration=seconds)
            SOURCES[case]=case
            rows=[run(root,case,mode) for mode in ('F','D1')]
            f,d=rows
            assert [s['answer'] for s in f['steps']]==[s['answer'] for s in d['steps']]
            assert f['proof']==d['proof'] and f['open']['clock']==d['open']['clock']
            for row in rows:
                print(json.dumps(row,separators=(',',':')),flush=True)
            if seconds==11:
                assert f['open']['profile']==d['open']['profile']=='D1'
                assert any(e['kind']=='fusion_fallback' for e in f['events'])
