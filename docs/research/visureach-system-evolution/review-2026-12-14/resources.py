"""Small regular-file accounting lab. Units and deadlines do not configure any product."""
import errno
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock, Thread
from lab import emit


class Book:
    def __init__(self,path,unit):
        self.path=path
        self.q=2*unit
        self.host=3*unit
        self.r=self.a=self.base=0
        self.held=False
        self.unknown=False
        self.lock=Lock()
        self.log=[]
        self.handle=None
        self.generation=1

    def record(self,event):
        seen={}
        for p in self.path.iterdir():
            s=p.stat()
            seen[s.st_dev,s.st_ino]=s.st_blocks*512
        if self.handle is not None and not self.handle.closed:
            s=os.fstat(self.handle.fileno())
            seen[s.st_dev,s.st_ino]=s.st_blocks*512
        actual=sum(seen.values())
        assert self.a+self.r<=self.q and self.a+self.r+self.base<=self.host
        assert self.unknown or actual<=self.a+self.r
        self.log.append(dict(seq=len(self.log),event=event,A=self.a,R=self.r,disk=actual,
                             held=self.held,unknown=self.unknown,other_host_charge=self.base,
                             generation=self.generation,unique_inodes=len(seen)))
        return actual

    def reserve(self,n):
        with self.lock:
            ok=(not self.unknown and self.a+self.r+n<=self.q and
                self.a+self.r+self.base+n<=self.host)
            if ok:
                self.r+=n
            self.record('reserve' if ok else 'deny')
            return ok

    def original(self,n,authorized):
        with self.lock:
            ok=(authorized and not self.unknown and self.a+self.r+self.base+n<=self.host)
            if ok:
                self.base+=n
            self.record('original_reserved' if ok else 'original_fallback_denied')
            return ok

    def write(self):
        self.handle=open(self.path/'part','xb',buffering=0)
        self.held=True
        assert self.handle.write(b'x'*1024)==1024
        os.fsync(self.handle.fileno())
        self.record('partial_sync_before_transfer')

    def reconcile(self,release=False):
        with self.lock:
            if self.unknown:
                self.record('unattributed')
                return
            size=self.record('inspect')
            if release:
                assert not size and not self.held
            self.a,self.r=size,0 if release else self.a+self.r-size
            self.record('settle' if release else 'transfer')

    def usable(self,session,allocation,current):
        with self.lock:
            ok=(not self.unknown and session==self.generation and allocation==current)
            self.record('accepted' if ok else 'denied_identity')
            return ok

    def evict(self,path):
        with self.lock:
            if self.held:
                self.record('eviction_refused')
                return False
            path.unlink()
            self.record('removed')
            return True

    def close(self):
        self.handle.close()
        self.held=False
        self.record('last_close')


def cases():
    out={}
    with TemporaryDirectory() as t:
        base=Path(t)
        sample=base/'size'
        sample.write_bytes(b'x'*1024)
        unit=sample.stat().st_blocks*512
        assert unit>0
        sample.unlink()
        out['fixture_only']=dict(allocation_unit=unit,Q=unit*2,host=unit*3)
        for case in ['D1','D2','D3','D4','D5']:
            folder=base/case
            folder.mkdir()
            b=Book(folder,unit)
            obj=folder/'part'
            if case=='D1':
                assert not b.reserve(3*unit)
                barrier=Barrier(2,timeout=5)
                wins=[]
                def reserve():
                    barrier.wait()
                    wins.append(b.reserve(2*unit))
                tasks=[Thread(target=reserve) for _ in range(2)]
                for th in tasks:
                    th.start()
                for th in tasks:
                    th.join()
                assert sorted(wins)==[False,True]
                assert not b.original(unit,False)
                assert b.original(unit,True)
                assert not b.original(unit,True)
                b.reconcile(True)
            elif case=='D2':
                assert b.reserve(2*unit)
                b.write()
                try:
                    raise OSError(errno.ENOSPC,'fixture injection')
                except OSError as e:
                    assert e.errno==errno.ENOSPC
                    b.record('injected_full_before_transfer')
                b.reconcile()
                assert b.a==unit and b.r==unit
                b.close()
                obj.unlink()
                b.reconcile(True)
            elif case=='D3':
                assert b.reserve(unit)
                b.write()
                b.reconcile()
                b.record('lease_expired_fenced')
                assert not b.reserve(unit*2) and b.held
                assert not b.evict(obj) and obj.exists()
                obj.unlink()
                assert b.record('unlinked_open')==unit and b.a==unit
                b.close()
                b.reconcile(True)
            elif case=='D4':
                assert b.reserve(unit)
                b.write()
                b.reconcile()
                alias=folder/'second-session'
                os.link(obj,alias)
                s=alias.stat()
                key=(s.st_dev,s.st_ino,b.generation)
                assert os.path.samefile(alias,obj) and not b.usable(2,key,key)
                assert b.record('second_session_alias_rejected')==unit
                obj.unlink()
                b.close()
                assert b.record('alias_remaining')==unit
                alias.unlink()
                b.reconcile(True)
                b.reconcile(True)
                (folder/'orphan').write_bytes(b'orphan')
                b.unknown=True
                b.reconcile()
                assert not b.reserve(unit)
            else:
                # Deterministically inject the same dev/inode tuple into a new generation.
                assert b.reserve(unit)
                b.write()
                b.reconcile()
                stat=obj.stat()
                key=(stat.st_dev,stat.st_ino,1)
                b.close()
                obj.unlink()
                b.reconcile(True)
                b.generation+=1
                assert b.reserve(unit)
                b.write()
                b.reconcile()
                current=key[:2]+(b.generation,)
                assert not b.usable(2,key,current) and not b.usable(1,current,current)
                assert b.usable(2,current,current)
                b.record('old_cleanup_rejected_injected_inode_reuse')
                assert b.a==unit
                b.close()
                obj.unlink()
                b.reconcile(True)
            out[case]=b.log
    return out


if __name__=='__main__':
    emit(cases())
