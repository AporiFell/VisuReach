"""Cold-hint / warm request comparison on private block-backed overlay copy."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import paired
from seek.bench import oracle

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--video',type=Path,required=True)
    p.add_argument('--sha',required=True);p.add_argument('--storage',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    rows=[]
    with tempfile.TemporaryDirectory(dir=a.storage) as d:
        path=Path(d)/'authorized_input.mp4'
        shutil.copyfile(a.video,path)
        with path.open('rb+') as f: os.fsync(f.fileno())
        original=paired.prewarm
        ids=[1,1363,2724]  # verified only for pinned 068
        assert a.sha=='615749322254b066f3f9009bef2790313fb7f579e4eb643edef09671c9fa35dd'
        assert paired.source_digest(path)==a.sha
        for rep,modes in enumerate((('warm','advised-cold'),('advised-cold','warm'))):
            for policy in modes:
                def prewarm(source):
                    if policy=='warm': return original(source)
                    with source.open('rb') as f: os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
                    return 0
                try:
                    paired.prewarm=prewarm
                    row=paired.submit(dict(path=str(path),pin=a.sha,arm='shared',proof='forward',ids=ids,fault=None),80)
                finally:
                    paired.prewarm=original
                assert 'failure' not in row
                rows.append(row|dict(policy=policy,repeat=rep))
        assert len({r['output_sha'] for r in rows})==1
        stream=oracle(path,ids,rows)
        fs=subprocess.check_output(['stat','-fc','%T',path],text=True).strip()
    a.out.write_text(json.dumps(dict(rows=rows,ids=ids,stream=stream,external_oracle=True,filesystem=fs,
             scope='only readiness of a private block-backed copy, advisory cache eviction; complete native request'),indent=2)+'\n')
