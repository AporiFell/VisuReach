"""Supplementary original DSH request pairs. No timing comparisons to shadow."""
from baseline import HERE, LOCK, Path, sys, json, save, shutil, tempfile, server, prepare

supply,py,ew,out=map(lambda s:Path(s).absolute(),sys.argv[1:])
out.mkdir()
with tempfile.TemporaryDirectory() as t:
    work=Path(t)
    root=prepare(work,supply,py,ew,out)
    shutil.copyfile(HERE/'pairs.mjs',root/'pairs.mjs')
    src=root/'media/clock.mkv'
    stats={}
    with server(root,py,work/'ds',work/'cache','dsh',stats) as (cl,_,_):
        cl.bind(src)
        stats['pairs']=cl.rpc('pilot-pairs',source=str(src),sha=LOCK['source'])
    save(out/'pairs.json',stats)
    for r in stats['pairs']:
        print(r['cancel_count'],[x['status'] for x in r['outcomes']],round(r['elapsed_ms']))
        assert [x['status'] for x in r['outcomes']]==['cancelled']*r['cancel_count']+['issued']*(2-r['cancel_count'])
