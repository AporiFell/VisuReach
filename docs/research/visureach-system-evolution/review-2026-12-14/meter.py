"""Isolated Linux I/O calibration. Does not change system cache or use user files."""
import mmap
import os
from pathlib import Path
import platform
import resource
import signal
from tempfile import TemporaryDirectory
from multiprocessing import Pipe
from lab import emit, digest

N=4*1024*1024


def snap(pid):
    fields=dict(line.split(': ') for line in Path(f'/proc/{pid}/io').read_text().splitlines())
    result={k:int(v) for k,v in fields.items()}
    result['rss_KiB']=int(Path(f'/proc/{pid}/status').read_text().split('VmRSS:')[1].split()[0])
    return result


def cpu(r):
    return r.ru_utime+r.ru_stime


def run(root,mode):
    source=root/'source'
    target=root/mode
    check=digest(source.read_bytes())  # request a buffered warm-up before both paths
    p,c=Pipe()
    pid=os.fork()
    if not pid:
        signal.alarm(10)
        p.close()
        c.send('ready')
        assert c.recv()=='read'
        try:
            fd=os.open(source,os.O_RDONLY|(os.O_DIRECT if mode=='direct' else 0))
            with mmap.mmap(-1,N) as buf:
                assert os.readv(fd,[buf])==N
                os.close(fd)
                c.send('read_done')
                assert c.recv()=='write'
                with open(target,'xb',buffering=0) as f:
                    assert f.write(buf)==N
                    os.fsync(f.fileno())
                c.send(dict(sha=digest(buf),n=N))
        except OSError as exc:
            c.send(dict(errno=exc.errno))
        assert c.recv()=='exit'
        os._exit(0)
    c.close()
    assert p.poll(10) and p.recv()=='ready'
    me=os.getpid()
    times=lambda:cpu(resource.getrusage(resource.RUSAGE_SELF))
    at=times()
    pre=snap(me)
    begin=snap(pid)
    p.send('read')
    assert p.poll(15)
    body=p.recv()
    read_stop=None
    if body=='read_done':
        read_stop=snap(pid)
        p.send('write')
        assert p.poll(12)
        body=p.recv()
    end=snap(pid)
    live=snap(me)
    p.send('exit')
    child,status,usage=os.wait4(pid,0)
    assert (child,status)==(pid,0)
    post=snap(me)
    root_cpu=times()-at
    p.close()
    if 'errno' not in body:
        assert body['sha']==check==digest(target.read_bytes())
    return dict(root_before=pre,child_before=begin,read_stop=read_stop,child_after=end,root_child_live=live,
                root_reaped=post,child_result=body,wait4_blocks=[usage.ru_inblock,usage.ru_oublock],
                child_maxrss_KiB=usage.ru_maxrss,child_cpu_s=cpu(usage),root_window_cpu_s=root_cpu,
                root_plus_waited_cpu_s=root_cpu+cpu(usage))


def audit(rows):
    result={}
    for mode in ('buffered','direct'):
        r=rows[mode]
        def delta(a,b):
            return [r[b][field]-r[a][field] for field in ('read_bytes','write_bytes')]
        child=delta('child_before','child_after')
        roll=delta('root_child_live','root_reaped')
        live=delta('root_before','root_child_live')
        wait=[n*512 for n in r['wait4_blocks']]
        read=delta('child_before','read_stop') if r['read_stop'] else None
        write=delta('read_stop','child_after') if r['read_stop'] else None
        result[mode]=dict(read_phase=read,write_phase=write,child=child,rollup=roll,live=live,wait_bytes=wait,
                          matches=(child==roll==wait and live==[0,0]))
    result['kernel_read_supported']=(all(result[m]['matches'] and rows[m]['child_result'].get('n')==N
        and result[m]['child'][1]>=N for m in ('buffered','direct')) and
        result['direct']['read_phase']==[N,0] and result['buffered']['read_phase']==[0,0])
    result['device_read']='UNVERIFIED'
    return result


if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        with open(root/'source','xb') as f:
            f.write(bytes(range(256))*(N//256))
            f.flush()
            os.fsync(f.fileno())
        rows={mode:run(root,mode) for mode in ('buffered','direct')}
        emit(dict(kernel=platform.release(),n=N,rows=rows,audit=audit(rows)))
