"""Publication rules: preserve numeric progress and exact hashes, never private media/receipts."""
import argparse,json,re
from pathlib import Path

def export(rows):
    for x in rows:
        r=dict(x)
        r['process_tree_sample_threads_max']=r.pop('ffmpeg_process_peak_threads')
        # Public hashes rather than evidence, timesteps or credentials.
        if 'seals' in r:
            for k in ('verification','attestation'):
                assert re.fullmatch('[0-9a-f]{64}',r['seals'][k])
        serialized=json.dumps(r,separators=(',',':'),allow_nan=False)
        if any(z in serialized for z in ('/tmp/','/workspace/','data:image/','X-Amz-','Bearer ','.mp4','registry.','file:')):
            raise ValueError('review unexpected private data')
        yield serialized
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('input',type=Path)
    q=p.parse_args()
    for r in export(map(json.loads,q.input.read_text().splitlines())):print(r)
