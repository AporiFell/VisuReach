"""Non-timing control: compare both audit encodings on the SAME two native documents."""
from contextlib import chdir
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys, json, gzip

from request import HERE, LazyCheckpoint, integrated, render, wire

def main():
    assert __debug__
    output=Path(sys.argv[1]).resolve()
    reference=json.loads((HERE/'paired.jsonl').read_bytes().splitlines()[0])
    original=LazyCheckpoint.artifact
    observed={}
    def checked(cp,cid,f):
        raw=original(cp,cid,f) # no alternate access path
        if f in ('routes.json','measurements.json.gz'):
            # Deliberately duplicate the parse in this small diagnostic ONLY.
            body=gzip.decompress(raw) if f.endswith('.gz') else raw
            key=cid+'/'+f
            observed[key]=dict(length=len(raw),raw=sha256(raw).hexdigest(),
                               writer_order=sha256(body).hexdigest(),
                               sorted_keys=sha256(wire(json.loads(body))).hexdigest())
        return raw
    with TemporaryDirectory() as folder, chdir(folder), patch.object(LazyCheckpoint,'artifact',checked):
        packet=render(Path(folder)/'bursts180.mkv',180)
        r=integrated(mode='window-native-hash',**packet)
        assert len(observed)==2
        restored=dict(r['checks'])
        for key,x in observed.items():
            assert r['checks'][key]==x['writer_order']
            assert r['native_files'][key]==dict(length=x['length'],sha256=x['raw'])
            restored[key]=x['sorted_keys']
        assert restored==reference['checks']
        assert r['attestation']==reference['attestation'] and r['verification']==reference['verification']
        assert sha256(wire([restored,r['verification'],r['attestation']])).hexdigest()==reference['normalized']
        record=dict(source_sha=packet['digest'], checked=observed, total_checks_matched=len(restored),
                    normalized=reference['normalized'],native_hash_mode=r['normalized'])
        with output.open('x') as f:
            print(json.dumps(record,sort_keys=True,indent=2),file=f)

if __name__=='__main__':
    main()
