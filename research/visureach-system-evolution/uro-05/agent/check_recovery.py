"""Control only. Full artifact bytes allocated by original Q6 before replay."""
import io, json
from pathlib import Path
from contextlib import chdir
from tempfile import TemporaryDirectory
from unittest.mock import patch
from collections import Counter
from rebuild import recover
from lifecycle import activate, Disk
import request

def check():
    publish,artifact=Disk.publish,request.LazyCheckpoint.artifact
    stores=[]
    rows=[]
    def save(d,*args):
        publish(d,*args)
        stores.append(d)
    def read(cp,cid,name):
        raw=artifact(cp,cid,name)
        if name!='routes.json':
            return raw
        store,=stores
        for mode in ('truncated','wrong_hash','wrong_binding','intact'):
            with TemporaryDirectory() as folder:
                fresh=Disk(folder,Counter(),0)
                try:
                    seal=dict(store.stats['routes'])
                    if mode=='wrong_hash':
                        seal['sha256']='0'*64
                    source=packet['digest'] if mode!='wrong_binding' else '0'*64
                    stream=io.BytesIO(raw if mode!='truncated' else raw[:-1])
                    try:
                        result=recover(stream,seal,source,packet['base'],fresh,chunk=4096)
                    except (ValueError,EOFError):
                        if mode=='intact':
                            raise
                        rows.append(dict(mode=mode,result='discard'))
                    else:
                        assert mode=='intact'
                        sql='select * from ix order by c,rn'
                        checked=0
                        for a,b in zip(store.db.execute(sql),fresh.db.execute(sql),strict=True):
                            assert a==b
                            checked+=1
                        rows.append(dict(mode=mode,result='match',index_entries=checked,**result))
                finally:
                    fresh.close()
        return raw
    with TemporaryDirectory() as folder,chdir(folder),patch.object(Disk,'publish',save), \
            patch.object(request.LazyCheckpoint,'artifact',read),activate():
        packet=request.render(Path(folder)/'bursts180.mkv',180)
        out=request.integrated(mode='window-native-hash',**packet)
        assert out['normalized']==json.loads((request.HERE/'hash_check.json').read_text())['native_hash_mode']
    return rows
if __name__=='__main__':
    assert __debug__
    print(json.dumps(check(),indent=2))
