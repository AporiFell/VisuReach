"""One replacement of final U5 draw, predeclared before reading its numeric effect."""
from pathlib import Path
from hashlib import file_digest
import json, os, subprocess as sp, sys, time
from matrix import metric, linux, U9_HOME
def main(root,out,fixture):
    history=out.read_text().splitlines()
    assert len(history)==14
    final=json.loads(history[-1]); assert final['i']==13 and final['arm']=='U5'
    assert (root/'13.json').is_file()
    counterfactual=out.parent/'quarantined.json'
    with counterfactual.open('x')as f:
        print(json.dumps(dict(reason='possible resource overlap with startup of the fault-control process',record=final)),file=f)
    before=linux()
    with fixture.open('rb')as f:assert file_digest(f,'sha256').hexdigest()==final['input_sha']
    start=time.time_ns()
    path=root/'13-replacement.json'
    code=sp.run(['taskset','-c','0',sys.executable,'-B',str(U9_HOME/'run9.py'),str(fixture),str(path),
                 '--cpu','1,2,3,4','--mode','joint','--seconds','120'],
       env=dict(os.environ,URO6_D1='off',U7='',U9_SLOTS='1',U9_LOGICAL_GIB='1')).returncode
    assert not code
    y=metric(path); assert y['seals']==final['seals'] and y['clock_sha']==final['clock_sha']
    row=dict(i=13,arm='U5',cmd_status=code,before=before,after=linux(),started=start,ended=time.time_ns(),matches=True,**y)
    clean=[]
    for i,line in enumerate(history[:-1]):
        old=json.loads(line)
        fixed=metric(root/f'{i}.json')
        assert old['seals']==fixed['seals']
        old.update(fixed)
        clean.append(old)
    clean.append(row)
    out.write_text(''.join(json.dumps(x,allow_nan=False,separators=(',',':'))+'\n' for x in clean))
if __name__=='__main__':
    root,out,f=sys.argv[1:]
    main(Path(root),Path(out),Path(f))
