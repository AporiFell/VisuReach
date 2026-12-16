"""Negative control: shorten (never extend) the clock cache lifetime and require re-probe."""
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys, json
from request import HERE, integrated, render
from seek import lease

class ExpireClock(lease.Store):
    def __init__(self,scope,cap,valid):
        super().__init__(scope,cap,valid,ttl_ns=1)

if __name__=='__main__':
    output=Path(sys.argv[1]).resolve()
    baseline=json.loads((HERE/'paired.jsonl').read_bytes().splitlines()[0])
    with TemporaryDirectory() as folder, chdir(folder), patch.object(lease,'Store',ExpireClock):
        packet=render(Path(folder)/'bursts180.mkv',180)
        row=integrated(mode='window',**packet)
        assert row['clock_reuse']['expired']==1 and row['mcp']['starts'].count('clock')==1
        assert row['normalized']==baseline['normalized']
        out={k:row[k] for k in ['clock_reuse','mcp','normalized','verification','attestation']}
        with output.open('x') as f:
            print(json.dumps(dict(ttl_ns=1,**out),sort_keys=True,indent=2),file=f)
