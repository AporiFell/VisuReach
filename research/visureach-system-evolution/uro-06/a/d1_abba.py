"""D1 serial joint vs ordered joint; no relation/ROI/proof inference."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'run'))
import d1_pairs
import d1_ordered


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('media',type=Path)
    p.add_argument('runtime',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--child',choices=('serial','ordered'))
    p.add_argument('--single',action='store_true',help='AB correctness smoke only')
    args=p.parse_args()
    if args.child:
        args.arm='joint'
        call=d1_ordered.activate if args.child=='ordered' else d1_pairs.activate
        with patch.object(d1_pairs,'activate',call):
            row=d1_pairs.run(args)
        row['arm']=args.child
        print(json.dumps(row,allow_nan=False))
        return
    order=['serial','ordered']
    if not args.single:
        order += order[::-1]
    rows=[]
    source=None
    for arm in order:
        with args.media.open('rb') as f:
            digest=file_digest(f,'sha256').hexdigest()
        if source is not None and digest!=source:
            raise RuntimeError('changed media')
        source=digest
        rows.append(json.loads(subprocess.check_output([sys.executable,'-B',__file__,
            str(args.media),str(args.runtime),str(args.out),'--child',arm])))
    same=all(row['checks']==rows[0]['checks'] for row in rows)
    with args.out.open('x') as f:
        json.dump(dict(exact=same,source_sha256=source,scope='D1–D6 only',rows=rows),
                  f,ensure_ascii=False,indent=2)
        f.write('\n')
    if not same:
        raise RuntimeError('D1 serial/ordered discrepancy')


if __name__=='__main__':
    main()
