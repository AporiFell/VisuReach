"""Linux-only cooperative I/O accounting calibration. No host, plugin or media."""
import json
import os
import platform
import signal
import tempfile
from pathlib import Path

if not __debug__:
    raise RuntimeError("assertions required")
N = 2**20

def counters(pid):
    d = dict(line.split(': ') for line in Path(f'/proc/{pid}/io').read_text().splitlines())
    return {k:int(d[k]) for k in ('rchar','wchar','read_bytes','write_bytes','cancelled_write_bytes')}

def trial(path):
    # Each barrier sends exactly one byte in either direction except the PID (8 bytes).
    go, send = os.pipe()
    hear, report = os.pipe()
    resume, release = os.pipe()
    root = os.fork()
    if not root:
        signal.alarm(10)
        assert os.read(go,1)==b'g'
        child = os.fork()
        if not child:
            signal.alarm(8)
            data=b'x'*N
            with open(path,'x+b',buffering=0) as f:
                assert f.write(data)==N
                os.fsync(f.fileno())
                f.seek(0)
                assert f.read(N)==data
            os.write(report,os.getpid().to_bytes(8,'little'))
            assert os.read(resume,1)==b'e'
            os._exit(0)
        result=os.waitid(os.P_PID,child,os.WEXITED|os.WNOWAIT)
        assert result.si_code==os.CLD_EXITED and result.si_status==0
        os.write(report,b'z')
        assert os.read(go,1)==b'w'
        assert os.waitpid(child,0)==(child,0)
        os.write(report,b'r')
        assert os.read(go,1)==b'q'
        os._exit(0)
    signal.alarm(15)
    d={'before':counters(root)}
    os.write(send,b'g')
    child=int.from_bytes(os.read(hear,8),'little')
    d.update(root_live=counters(root),child_live=counters(child))
    os.write(release,b'e')
    assert os.read(hear,1)==b'z'
    d["root_zombie"]=counters(root)
    os.write(send,b'w')
    assert os.read(hear,1)==b'r'
    d['root_reaped']=counters(root)
    os.write(send,b'q')
    assert os.waitpid(root,0)==(root,0)
    signal.alarm(0)
    for fd in (go,send,hear,report,resume,release):
        os.close(fd)
    # One closed subtree only. Reaped snapshot includes child. Never add the child twice.
    for k,control in [('rchar',1),('wchar',8)]:
        assert d['root_live'][k]-d['before'][k]<N
        assert d['root_zombie'][k]-d['before'][k]<N
        assert d['child_live'][k]+int(k=='rchar')-control==N
        assert d['root_reaped'][k]-d['root_zombie'][k]-1==d['child_live'][k]+int(k=='rchar'),d
    return d

with tempfile.TemporaryDirectory() as temp:
    trials=[trial(Path(temp)/str(i)) for i in range(3)]
print(json.dumps(dict(kernel=platform.release(),payload_B=N,trials=trials),indent=2))
