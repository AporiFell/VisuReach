"""Linux process-death fixtures. Single synthetic job per temporary database."""
import ctypes
import json
import os
from pathlib import Path
import signal
import sqlite3
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from lab import digest, emit

BODY=b'calibration-only'
SHA=digest(BODY)
PARENT=digest(b'parent')
STEPS=['create','sync','verify','publish_file','directory','manifest','index','account','commit','jsonl']
TOKEN=(1,1,1)


def syncdir(d):
    fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def tx(d):
    db=sqlite3.connect(d/'state.db',timeout=5)
    try:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    finally:
        db.close()


def init(d):
    with tx(d) as db:
        db.execute('CREATE TABLE job(policy,task,owner,now,expires,session,parent,input,held)')
        db.execute("INSERT INTO job VALUES(1,1,1,0,2,'s',?,?,0)",(PARENT,SHA))
        db.execute('CREATE TABLE live(user PRIMARY KEY)')
        db.executemany('INSERT INTO live VALUES(?)',[('a',),('b',)])
        db.execute('CREATE TABLE manifest(task PRIMARY KEY,owner,policy,file,hash,parent)')
        db.execute('CREATE TABLE idx(task PRIMARY KEY,hash)')
        db.execute('CREATE TABLE quota(a,r)')
        db.execute('INSERT INTO quota VALUES(0,?)',(os.statvfs(d).f_frsize*2,))
        db.execute('CREATE TABLE delivery(task,user,slot,hash,PRIMARY KEY(task,user,slot))')
    syncdir(d)


def allowed(db,token):
    p,t,o,now,expires,session,parent,expected,_=db.execute('SELECT * FROM job').fetchone()
    return ((p,t,o)==token and now<expires and session=='s' and parent==PARENT and
            expected==SHA and bool(db.execute('SELECT 1 FROM live').fetchone()))


def stats(d,event):
    with tx(d) as db:
        job=db.execute('SELECT policy,task,owner,now,expires,held FROM job').fetchone()
        a,r=db.execute('SELECT * FROM quota').fetchone()
        count=lambda name: db.execute('SELECT count(*) FROM '+name).fetchone()[0]
        return dict(event=event,epochs=job[:3],clock=job[3],expires=job[4],held=job[5],
                    A=a,R=r,disk=sum(x.stat().st_blocks*512 for x in d.glob('obj.*')),
                    subscribers=count('live'),manifest=count('manifest'),index=count('idx'),
                    deliveries=count('delivery'),
                    committed_objects=db.execute('SELECT task,owner,policy,hash,parent FROM manifest ORDER BY task').fetchall(),
                    subscriber_slots=db.execute('SELECT task,user,slot,hash FROM delivery ORDER BY task,user,slot').fetchall())


def journal(d,db):
    # A disposable projection, rebuilt from authoritative rows under the same writer lock.
    rows=[['publish',*r] for r in db.execute('SELECT * FROM manifest ORDER BY task')]
    rows.extend(['submit',*r] for r in db.execute('SELECT * FROM delivery ORDER BY task,user,slot'))
    with open(d/'pending','w') as f:
        for row in rows:
            f.write(json.dumps(row)+'\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(d/'pending',d/'receipts.jsonl')
    syncdir(d)


def publish(d,token,stop=None,trace=None):
    def checkpoint(stage):
        if trace is not None:
            trace.send(stage)
        if stop==stage:
            os._exit(73)
    p,t,o=token
    with tx(d) as db:
        if not allowed(db,token):
            return 'fenced'
        if db.execute('SELECT 1 FROM manifest WHERE task=?',(t,)).fetchone():
            return 'exists' if valid_file(d,db) else 'quarantine'
        if db.execute('SELECT r FROM quota').fetchone()[0]<os.statvfs(d).f_frsize:
            return 'unreserved'
        temp=d/f'obj.{t}.{o}.part'
        final=temp.with_suffix('.bin')
        if temp.exists() or final.exists():
            return 'needs_recovery'
        with open(temp,'xb',buffering=0) as f:
            checkpoint('create')
            assert f.write(BODY)==len(BODY)
            os.fsync(f.fileno())
            checkpoint('sync')
        assert digest(temp.read_bytes())==SHA
        checkpoint('verify')
        assert allowed(db,token)
        os.rename(temp,final)
        checkpoint('publish_file')
        syncdir(d)
        checkpoint('directory')
        db.execute('INSERT INTO manifest VALUES(?,?,?,?,?,?)',(t,o,p,final.name,SHA,PARENT))
        checkpoint('manifest')
        db.execute('INSERT INTO idx VALUES(?,?)',(t,SHA))
        checkpoint('index')
        size=final.stat().st_blocks*512
        assert size<=db.execute('SELECT r FROM quota').fetchone()[0]
        db.execute('UPDATE quota SET a=?,r=0',(size,))
        checkpoint('account')
    checkpoint('commit')
    with tx(d) as db:
        journal(d,db)
    checkpoint('jsonl')
    return 'published'


def valid_file(d,db):
    row=db.execute('''SELECT m.file,m.hash FROM manifest m JOIN idx i USING(task)
        JOIN job j USING(task) WHERE j.policy=m.policy AND j.owner=m.owner
        AND m.hash=i.hash AND j.parent=m.parent AND j.input=m.hash''').fetchone()
    if not row or row[1]!=SHA or not (d/row[0]).is_file():
        return False
    return digest((d/row[0]).read_bytes())==SHA


def recover(d,continuity):
    with tx(d) as db:
        if not continuity or db.execute('SELECT held FROM job').fetchone()[0]:
            return 'isolated'
        if not valid_file(d,db):
            if db.execute('SELECT 1 FROM manifest').fetchone():
                return 'quarantine'
            for path in d.glob('obj.*'):
                path.unlink()
            syncdir(d)
            db.execute('UPDATE quota SET a=0,r=0')
            state='rolled_back'
        else:
            state='consistent'
        journal(d,db)
        return state


def deliver(d,user,token=TOKEN):
    with tx(d) as db:
        if not (allowed(db,token) and valid_file(d,db) and
                db.execute('SELECT 1 FROM live WHERE user=?',(user,)).fetchone()):
            return 'denied'
        changed=db.execute('INSERT OR IGNORE INTO delivery VALUES(?,?,0,?)',
                           (token[1],user,SHA)).rowcount
    with tx(d) as db:
        journal(d,db)
    return 'submitted' if changed else 'duplicate'


def cancel(d,user):
    with tx(d) as db:
        db.execute('DELETE FROM live WHERE user=?',(user,))
        if not db.execute('SELECT 1 FROM live').fetchone():
            db.execute('UPDATE job SET task=task+1')


def fork_writer(d,token=TOKEN,stop=None):
    from multiprocessing import Pipe
    parent,child=Pipe()
    pid=os.fork()
    if pid==0:
        parent.close()
        signal.alarm(12)
        child.send('ready')
        assert child.recv()=='go'
        child.send(publish(d,token,stop,child))
        os._exit(0)
    child.close()
    assert parent.poll(5) and parent.recv()=='ready'
    return pid,parent


def finish(worker,code=0):
    pid,pipe=worker
    assert os.waitpid(pid,0)==(pid,code<<8)
    events=[]
    while True:
        try:
            events.append(pipe.recv())
        except EOFError:
            break
    pipe.close()
    return events


def exercise():
    out={}
    with TemporaryDirectory() as tmp:
        def new(name):
            d=Path(tmp)/name
            d.mkdir()
            init(d)
            return d
        d=new('partial')
        log=[stats(d,'start')]
        cancel(d,'a')
        log.append(stats(d,'a left'))
        assert publish(d,TOKEN)=='published'
        assert deliver(d,'a')=='denied'
        assert deliver(d,'b')=='submitted' and deliver(d,'b')=='duplicate'
        log.append(stats(d,'b only'))
        assert log[-1]['deliveries']==1
        d=new('joint')
        assert publish(d,TOKEN)=='published'
        cancel(d,'a')
        assert deliver(d,'a')=='denied' and deliver(d,'b')=='submitted'
        log.append(stats(d,'separate job: cancel a after publish before submit'))
        for step in (log[2],log[3]):
            assert step['manifest']==1 and step['subscriber_slots']==[(1,'b',0,SHA)]
        out['E1']=log

        d=new('last')
        late=fork_writer(d)
        cancel(d,'a')
        cancel(d,'b')
        log=[stats(d,'last cancelled')]
        late[1].send('go')
        assert finish(late)==['fenced']
        log.append(stats(d,'late refused and writer reaped'))
        assert recover(d,True)=='rolled_back'
        with tx(d) as db:
            db.execute("INSERT INTO live VALUES('new')")
        assert publish(d,TOKEN)=='fenced'
        log.append(stats(d,'no revival'))
        out['E2']=log

        d=new('compete')
        writers=[fork_writer(d),fork_writer(d)]
        for _,pipe in writers:
            pipe.send('go')
        results=sorted([finish(w)[-1] for w in writers])
        assert results==['exists','published']
        assert publish(d,TOKEN)=='exists'
        log=[stats(d,'one commit for two contenders and retry')]
        assert log[0]['manifest']==1
        d=new('owner')
        stale=fork_writer(d)
        with tx(d) as db:
            db.execute('UPDATE job SET now=expires')
        assert publish(d,TOKEN)=='fenced'
        log.append(stats(d,'expired even before replacement'))
        with tx(d) as db:
            db.execute('UPDATE job SET owner=2,expires=4')
        assert publish(d,(1,1,2))=='published'
        stale[1].send('go')
        assert finish(stale)==['fenced']
        assert deliver(d,'a',TOKEN)=='denied'
        log.append(stats(d,'old resumed after new commit'))
        with tx(d) as db:
            db.execute('UPDATE job SET policy=2')
        assert deliver(d,'b',(1,1,2))=='denied'
        log.append(stats(d,'policy advanced independently'))
        out['E3']=dict(events=log,contenders=results)

        crashes={}
        for i,stage in enumerate(STEPS):
            d=new(stage)
            w=fork_writer(d,stop=stage)
            w[1].send('go')
            reached=finish(w,73)
            assert reached==STEPS[:i+1]
            committed=int(stage in ['commit','jsonl'])
            before=stats(d,'after exit')
            assert before['manifest']==before['index']==committed
            assert before['A']+before['R']>=before['disk']
            assert recover(d,False)=='isolated'
            state=recover(d,True)
            first=stats(d,'reconciled')
            saved=(d/'receipts.jsonl').read_bytes()
            assert recover(d,True)==state and first==stats(d,'reconciled')
            assert saved==(d/'receipts.jsonl').read_bytes()
            assert len(saved.splitlines())==committed
            assert first['R']==0 and first['A']==first['disk'] and bool(first['A'])==bool(committed)
            assert publish(d,TOKEN)==('exists' if committed else 'unreserved')
            crashes[stage]=dict(reached=reached,before=before,recovery=state,after=first,
                                replay_equal=True,journal_sha=digest(saved))
        for fault in ['corrupt','missing_parent']:
            d=new(fault)
            assert publish(d,TOKEN)=='published'
            if fault=='corrupt':
                (d/'obj.1.1.bin').write_bytes(b'z'*len(BODY))
            else:
                with tx(d) as db:
                    db.execute('UPDATE job SET parent=NULL')
            assert recover(d,True)=='quarantine' and deliver(d,'a')=='denied'
            assert publish(d,TOKEN) in ('fenced','quarantine')
            crashes[fault]=stats(d,'quarantine')
        out['E4']=crashes
        out['E5']=orphan(new('coordinator'))
    return out


def orphan(d):
    # Linux subreaper affects only this dedicated fixture process. Own child and grandchild only.
    assert ctypes.CDLL(None).prctl(36,1,0,0,0)==0
    from multiprocessing import Pipe
    parent,kid=Pipe()
    with tx(d) as db:
        db.execute('UPDATE job SET held=1')
    coordinator=os.fork()
    if coordinator==0:
        parent.close()
        if os.fork()==0:
            signal.alarm(10)
            with open(d/'obj.child','xb') as f:
                f.write(BODY)
                f.flush()
                os.fsync(f.fileno())
                kid.send(os.getpid())
                assert kid.recv()=='ping'
                kid.send('alive')
                kid.recv()
            os._exit(1)
        os._exit(72)
    kid.close()
    assert os.waitpid(coordinator,0)==(coordinator,72<<8)
    assert parent.poll(5)
    child=parent.recv()
    parent.send('ping')
    assert parent.poll(5) and parent.recv()=='alive'
    cancel(d,'a')
    cancel(d,'b')
    with tx(d) as db:
        db.execute('UPDATE job SET policy=policy+1')
    assert deliver(d,'a')=='denied'
    assert recover(d,True)=='isolated'
    log=[stats(d,'coordinator gone, child alive, task fenced')]
    assert log[0]['R']>=log[0]['disk']>0
    os.kill(child,signal.SIGTERM)
    assert os.waitpid(child,0)==(child,signal.SIGTERM)
    parent.close()
    log.append(stats(d,'confirmed single descendant exit, still charged'))
    with tx(d) as db:
        db.execute('UPDATE job SET held=0')
    assert recover(d,False)=='isolated'
    assert recover(d,True)=='rolled_back'
    log.append(stats(d,'fixture continuity proven, cleaned'))
    assert log[-1]['R']==log[-1]['disk']==0
    return log


if __name__=='__main__':
    signal.alarm(60)
    emit(exercise())
