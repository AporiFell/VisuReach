"""Non-timing live control: one fresh full request and regression over every page."""
import json, os, sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from hashlib import sha256
import request
from lifecycle import Disk, Pages, activate, encode

def check(mode,cap):
    artifact=request.LazyCheckpoint.artifact
    disk=Disk.publish
    expected=json.loads((request.HERE/'hash_check.json').read_bytes())
    held=[]
    checks={}
    def publish(store,*args):
        disk(store,*args)
        held.append(store)
    def read(cp,cid,name):
        raw=artifact(cp,cid,name)
        if name=='routes.json':
            assert sha256(raw).hexdigest()==expected['checked']['c4/routes.json']['raw']
            if mode=='dirty':
                return raw
            store,=held
            # Test-only reference on this 51-frame control, not an optimization.
            doc=json.loads(raw)
            for ch in doc['enabled']:
                if ch=='E':
                    rows=doc['evolution']
                elif ch=='spatial':
                    rows=[v for group in doc['domains_by_pts'].values() for v in group]
                else:
                    rows=[v for p,group in doc['per_pts'].items() for v in group
                          if v['channel']==ch and int(p)==v['pts'][0]]
                lazy=Pages(store,ch)
                assert len(lazy)==len(rows)
                compared=[]
                for j in range(0,len(rows)+11,11):
                    compared.extend(lazy[j:j+11])
                assert encode(compared)==encode(rows)
                checks[ch]=len(rows)
        if name=='measurements.json.gz':
            assert sha256(raw).hexdigest()==expected['checked']['c4/measurements.json.gz']['raw']
        return raw
    with TemporaryDirectory() as folder, chdir(folder), patch.object(Disk,'publish',publish), \
            patch.object(request.LazyCheckpoint,'artifact',read), activate(mode,cap) as stats:
        packet=request.render(Path(folder)/'bursts180.mkv',180)
        result=request.integrated(mode='window-native-hash',**packet)
        assert result['normalized']==expected['native_hash_mode']
    return dict(mode=mode,cap=cap,normalized=result['normalized'],page_rows_verified=checks,
        original_hash_verified=True,source=packet['digest'],page_reads=stats['page_reads'],
        cache_peak_encoded=stats['endpoint_cache_peak_encoded'],db=stats['db_bytes'],
        e_reads=[stats[k+'_read_bytes'] for k in ('R3','R4')],witnesses_retired=[stats[k+'_last_use'] for k in ('R3','R4')])

if __name__=='__main__':
    assert __debug__
    print(json.dumps(check(sys.argv[1],int(sys.argv[2])),sort_keys=True))
