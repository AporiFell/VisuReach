"""Loaded only by the traced Python child. Record aggregate boundaries, not arguments."""
import sys
import time

start = time.monotonic_ns()/1e6
import atexit
import json
import os
import subprocess

events = []


def observe(event, args):
    if event=='exec' and os.path.basename(getattr(args[0], 'co_filename',''))=='evidence.py':
        events.append(['worker',time.monotonic_ns()/1e6])


sys.addaudithook(observe)


class Child(subprocess.Popen):
    def __init__(self, args, *rest, **kw):
        self.begin = time.monotonic_ns()/1e6
        self.label = 'frames' if '-show_frames' in args else os.path.basename(args[0])
        super().__init__(args,*rest,**kw)

    def wait(self, *args, **kw):
        code = super().wait(*args,**kw)
        if self.begin is not None:
            events.append([self.label,self.begin,time.monotonic_ns()/1e6,code])
            self.begin = None
        return code


subprocess.Popen = Child


@atexit.register
def record():
    modules = sorted(k for k in sys.modules if k in ('cv2','numpy','PIL','resumable') or 'evidence' in k)
    with open(os.environ['VR8_LOG'],'a') as out:
        print(json.dumps(dict(script=os.path.basename(sys.argv[0]),start=start,
                              end=time.monotonic_ns()/1e6,modules=modules,python=events)),file=out)
