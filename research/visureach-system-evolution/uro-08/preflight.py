"""Local gate only. Does not acquire or publish media."""
import json
from pathlib import Path
import sys
from series8 import FROZEN, NAMES, SEAL, media
from worker import bind
from trials import snapshot

if __name__=='__main__':
    root,case=sys.argv[1:]
    row,=[r for r in FROZEN['selection'] if r['video_id']==case]
    record=dict(case=case,revision=FROZEN['revision'],sha256=SEAL[NAMES[case]],
                member='data/'+NAMES[case]+'.mp4',
                archive={k:row[k] for k in ('chunk','header_offset','compressed_bytes',
                                          'bytes','crc32','archive_bytes')},
                environment=snapshot(),worker=bind())
    try:
        path,_=media(Path(root),case)
    except (FileNotFoundError,ValueError) as e:
        print(json.dumps(dict(**record,status='BLOCKED',reason=str(e))))
        sys.exit(3)
    from evidenweft_runtime import indexing
    from admission import select,host
    meta,clock=indexing.probe_source(path)
    if meta['sha256']!=record['sha256']:
        raise ValueError('changed input')
    print(json.dumps(dict(**record,status='MATCHED',
        advice=select(meta['width'],meta['height'],clock,host(),reviewed=True))))
