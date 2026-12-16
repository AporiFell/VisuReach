"""Optional host accounting control: read-only digest of a private overlay copy.
Not part of the paired benchmark and not a cold replica of MCP execution.
"""
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter_ns

def counts():
    return {k:int(v) for k,v in (l.split(':') for l in Path('/proc/self/io').read_text().splitlines())}

source,storage=map(Path,sys.argv[1:3])
with tempfile.TemporaryDirectory(dir=storage) as d:
    p=Path(d)/'private-fixture'
    shutil.copyfile(source,p)
    with p.open('rb+') as f: os.fsync(f.fileno())
    rows=[]
    for label in ['warm','advised-cold','advised-cold','warm']:
        with p.open('rb') as f:
            if label=='advised-cold':
                os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
            else:
                file_digest(f,'sha256');f.seek(0)
            before=counts();t=perf_counter_ns(); sha=file_digest(f,'sha256').hexdigest()
            ns=perf_counter_ns()-t;after=counts()
            rows.append(dict(advice=label,wall_ns=ns,sha256=sha,
                             io={k:v-before[k] for k,v in after.items()}))
    assert len({x['sha256'] for x in rows})==1
    print(json.dumps(dict(media_bytes=p.stat().st_size,
            file_system=subprocess.check_output(['stat','-fc','%T',p],text=True).strip(),
            caveat='Per-file DONTNEED is advisory; filesystem/host lower caches and OS load are not reset.',
            rows=rows),indent=2))
