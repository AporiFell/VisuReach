"""Independent replay of the positive E control with an explicit disk spill root."""
import json, os, sys, tempfile
from pathlib import Path
from request import HERE, render, save
from monitor import run

if __name__=='__main__':
    assert Path(os.environ['URO4_SPILL_ROOT']).is_dir()
    baseline=json.loads((HERE/'paired.jsonl').read_bytes().splitlines()[0])
    with tempfile.TemporaryDirectory() as folder:
        packet=render(Path(folder)/'bursts180.mkv',180)
        row=run(dict(mode='window',**packet),110)
        assert row['status']=='complete' and row['normalized']==baseline['normalized']
        assert row['pages']['closed'] and row['details']['evolution_across_eight']>0
        save(sys.argv[1],dict(input_sha=packet['digest'],expected_frames=packet['n'],**row))
