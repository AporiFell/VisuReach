"""One untimed-authorship supplement per low-cadence input; not included in ABBA."""
from chain import prepare, fixture, run, Path, tempfile, sys, json, wire
src,out=sys.argv[1:]
source={row['video']:row for row in map(json.loads,Path(src).read_text().splitlines())}
with open(out,'wb') as target:
    for key,row in source.items():
        with tempfile.TemporaryDirectory() as folder:
            packet=prepare(fixture(Path(folder)/(key+'.mkv'),int(key.removeprefix('control'))))
            r=run(dict(mode='lease',**packet),90)
            assert r['status']=='complete' and r['normalized']==row['normalized'] and r['checks']==row['checks']
            target.write(wire(dict(video=key,normalized=r['normalized'],details=r['details']))+b'\n')
            target.flush()
