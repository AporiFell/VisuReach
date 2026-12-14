"""Local specification model. Uses a real private pipe, never a host transport."""
import os
from threading import Barrier, RLock, Thread
from lab import digest, emit

BODY=b'fixture:frame-2'


class Gate:
    def __init__(self, channel):
        self.channel=channel
        self.policy=1
        self.users={'one':1,'two':1}
        self.log=[]
        self.lock=RLock()
        self.outputs=[]
        self.revoked=set()

    def ticket(self,user):
        with self.lock:
            return self.policy,user,self.users[user],self.channel,'fixture-r1',0

    def event(self,op,ticket,body=None):
        with self.lock:
            p,u,g,c,r,s=ticket
            self.log.append(dict(seq=len(self.log),op=op,policy=p,user=u,subscriber_epoch=g,
                                 slot=s,channel=c,revision=r,current_policy=self.policy,
                                 current_epoch=self.users[u],sha=None if body is None else digest(body)))

    def revoke(self,user=None):
        with self.lock:
            t=self.ticket(user or 'one')
            if user:
                self.users[user]+=1
                self.revoked.add(user)
            else:
                self.policy+=1
                self.revoked.update(self.users)
            self.event('revoke_user' if user else 'revoke_domain',t)

    def allowed(self,t):
        return t[1] not in self.revoked and t==self.ticket(t[1])

    def operation(self,t,op,action):
        with self.lock:
            if not self.allowed(t):
                self.event(op+'_denied',t)
                return False
            action()
            self.event(op,t)
            return True

    def submit(self,t,body):
        # Only fixture-sized records. No yield to competing policy changes within the lock.
        assert 0<len(body)<=512
        with self.lock:
            if not self.allowed(t):
                self.event('denied',t)
                return False
            rd,wr=os.pipe()
            try:
                assert os.write(wr,body)==len(body)
                self.event('committed',t,body)
                got=os.read(rd,len(body))
                assert got==body
                self.outputs.append(got.hex())
                self.event('readable',t,got)
            finally:
                os.close(wr)
                os.close(rd)
            return True


def scenario(channel,case):
    g=Gate(channel)
    t=g.ticket('one')
    other=g.ticket('two')
    barrier=Barrier(2,timeout=5)
    result=[]
    actions=[]

    def worker():
        g.event('running',t)
        if case!='C1':
            g.event('computed',t)
            if channel=='DSH':
                g.event('plugin_delivered',t,BODY)
        if case in ('C3','C4'):
            assert g.allowed(t)
            g.event('prepared',t,BODY)
        if case=='C4':
            assert g.submit(t,BODY)
        barrier.wait()
        barrier.wait()
        if case in ('C1','C2'):
            assert not g.operation(t,'read' if case=='C1' else 'publication',lambda:actions.append(BODY))
        if channel=='DSH':
            g.event('readImage_requested',t)
        result.append(g.submit(t,BODY))

    thread=Thread(target=worker)
    thread.start()
    barrier.wait()
    scoped=case in ('C1','C3')
    g.revoke('one' if scoped else None)
    barrier.wait()
    thread.join(5)
    assert not thread.is_alive() and result==[False]
    assert not actions and g.submit(other,BODY)==scoped
    # Explicit regrant of the new epoch in this model.
    new=g.ticket('one')
    assert not g.submit(new,BODY)
    g.revoked.remove('one')
    g.event('grant',new)
    assert not g.submit(t,BODY) and g.submit(new,BODY)
    for idx,val in [(3,'other-channel'),(4,'fixture-r2'),(5,1)]:
        wrong=list(new)
        wrong[idx]=val
        assert not g.submit(tuple(wrong),BODY)
    assert g.outputs==[BODY.hex()]*(1+int(scoped)+int(case=='C4'))
    return dict(events=g.log,pipe_hex=g.outputs,real_host='NOT_RUN')


if __name__=='__main__':
    emit({channel:{case:scenario(channel,case) for case in ('C1','C2','C3','C4')}
          for channel in ('MCP','DSH')})
