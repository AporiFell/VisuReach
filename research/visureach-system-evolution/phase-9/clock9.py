"""Temporary producer attached to the existing Python ffprobe call."""
import hashlib
import json
import os
import subprocess
import sys
import time

original = subprocess.run
pending = None


def publish():
    # Called only after a successful main(). Never attach the clock to an error.
    if pending is not None:
        print('CDE_CLOCK '+pending, file=sys.stderr)


def capture(argv, *args, **kw):
    global pending
    if (not isinstance(argv, list) or '-show_frames' not in argv or
            '-show_entries' not in argv or 'v:0' not in argv):
        return original(argv, *args, **kw)
    # Preserve the probe. Request the absolute stream index and integer durations too.
    cmd = list(argv)
    i = cmd.index('-show_entries')+1
    cmd[i] = cmd[i].replace('frame=', 'frame=duration,pkt_duration,').replace('stream=', 'stream=index,')
    p = original(cmd, *args, **kw)
    if not p.returncode:
        start = time.monotonic_ns()
        try:
            data = json.loads(p.stdout)
            stream, = data['streams']
            frames = data['frames']
            if len(frames) > 8192:
                return p
            rows = [[f['pts'], f['pts_time'], f.get('duration', f.get('pkt_duration'))] for f in frames]
            body = json.dumps(rows, separators=(',', ':'))
            seal = dict(count=len(rows), stream=stream['index'], base=stream['time_base'], segment=0,
                        source=os.environ['CDE_SOURCE'], digest=hashlib.sha256(body.encode()).hexdigest(),
                        body=body, missing=sum(r[2] is None for r in rows))
            seal['producer_ms'] = (time.monotonic_ns()-start)/1e6
            if pending is None and len(body) <= 524288:
                pending = json.dumps(seal, separators=(',', ':'))
        except (KeyError, TypeError, ValueError):
            pass  # Product still validates its probe and can use its ordinary path.
    return p


subprocess.run = capture
