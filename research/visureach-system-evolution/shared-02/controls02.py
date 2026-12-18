"""Dry identity, access, cache validation plus optional native clock-leg attribution."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from contextlib import contextmanager
import json,subprocess
import numpy as np

from closure import Grant
from media02 import Media
from retention02 import Bands
from seek import route
from run import stats,delta

def deny(f):
    try:f()
    except ValueError:return True
    raise AssertionError("access shouldn't survive changed scope")

def unit():
    out={}
    with TemporaryDirectory() as d:
        p=Path(d)/'f';p.write_bytes(b'frozen')
        g=Grant('test-artifact',sha256(b'frozen').hexdigest(),3)
        authorized=True
        m=Media(p,g,lambda q:authorized and q==g)
        m.guard(content=True)
        authorized=False
        out['revocation']=deny(m.guard)
        authorized=True
        p.write_bytes(b'edited')
        out['changed_revision']=deny(m.guard)
        m.close();out['closed']=deny(m.guard)
    g=Bands(8,4096,groups=3)
    x=np.arange(64,dtype=np.uint8).reshape(8,8)
    g.known.add(1)  # a previously admitted observation, not external future information
    g[1]=x
    assert 1 in g.hot and not g[1].flags.writeable
    g[3]=x.copy()
    assert 3 not in g.hot and 3 in g
    for k in range(8):g[k]=x.copy()
    assert g.n<=g.limit
    g.clear()
    assert g.n==0 and not g.known
    out['readonly_scoped_bounded_retention']=True
    return out

@contextmanager
def exact_clock_legs(audit):
    """Keep original probe producer and binder; time each host leg, separate from Node RPC."""
    plan=route.Plan.__call__
    rpc=route.Demand._rpc
    def timed(self,req):
        t=stats()
        value=plan(self,req)
        audit.append(dict(kind='prior_proof_plan',cost=delta(t),raw_bytes=self.metrics.get('raw_bytes'),
                    probes=self.metrics.get('probes')))
        return value
    start=subprocess.Popen.__init__
    wait=subprocess.Popen.wait
    def transmission(self,method,**params):
        t=stats()
        before=self._stats['request_bytes'],self._stats['response_bytes']
        value=rpc(self,method,**params)
        a,b=self._stats['request_bytes'],self._stats['response_bytes']
        audit.append(dict(kind='native_rpc_'+params.get('name',method),cost=delta(t),
                          request_bytes=a-before[0],response_bytes=b-before[1]))
        return value
    def spawn(self,args,*a,**kw):
        t=stats();v=start(self,args,*a,**kw)
        if isinstance(args,(tuple,list)):
            exe=Path(args[0]).name
            if exe in ('ffprobe','ffmpeg','node'):
                audit.append(dict(kind='spawn_'+exe,cost=delta(t)))
            if exe=='ffprobe':
                self.s02_clock_audit=(t,'complete_clock' if '-show_frames' in args else 'stream_metadata')
        return v
    def finished(self,*a,**kw):
        rc=wait(self,*a,**kw)
        q=getattr(self,'s02_clock_audit',None)
        if q is not None:
            self.s02_clock_audit=None
            audit.append(dict(kind=q[1],cost=delta(q[0]),returncode=rc))
        return rc
    with patch.object(route.Plan,'__call__',timed),patch.object(route.Demand,'_rpc',transmission),patch.object(subprocess.Popen,'__init__',spawn), (
             patch.object(subprocess.Popen,'wait',finished)):
        yield

if __name__=='__main__':print(json.dumps(unit(),indent=2))
