"""Observe subprocess launches independently of FFREPORT, without recording paths or payloads."""
from pathlib import Path
import sys

from closure import Grant, digest, wire
from joint03 import joint
from sources03 import MEDIA, PINS


def audit(root, case):
    source = MEDIA[case]
    src = root / (source + '.mp4')
    grant = Grant('s03-spawn-audit', PINS[source], 1)
    events = []

    def observe(event, args):
        if event != 'subprocess.Popen':
            return
        executable, argv, _, _ = args
        name = Path(executable).name
        if name in ('ffprobe', 'ffmpeg') and str(src) in [str(x) for x in argv]:
            events.append(dict(tool=name, frames='-show_frames' in argv, decoder='-i' in argv,
                               info=any('showinfo=' in str(x) for x in argv)))

    sys.addaudithook(observe)
    prior = None
    for mode in 'EGF':
        events.clear()
        with joint(src, grant, lambda other: other == grant, mode) as (task, media):
            answer = task.observe('dacf', task.pts[0], task.pts[-1])
            current = (task.binding, digest(media.key), digest(answer['data']))
            if prior is not None:
                assert current == prior
            prior = current
            assert sum(x['frames'] for x in events) == int(mode == 'E')
            assert sum(x['decoder'] for x in events) == 1
            assert sum(x['info'] for x in events) == int(mode != 'E')
            print(wire(dict(case=case, mode=mode, seals=current, launches=events)).decode(), flush=True)


if __name__ == '__main__':
    audit(Path(sys.argv[1]), sys.argv[2])
