"""Opt-in MCP sidecar: research measurements + real Node 0.6 delivery and verification."""
from contextlib import ExitStack
from pathlib import Path
from argparse import ArgumentParser
import base64,json,re,struct,sys
from hashlib import sha256

from adaptive import seal
from closure import Grant,digest,wire
from planner import require
from seek import route
from media02 import CurrentPlan,bind_analysis
from measurements import retrieve as retrieve_capabilities
from native_batch02 import batched
from retention02 import configure
from bench import MEDIA,PINS

OPS=('R0','R1','R3','R4','E','spatial','amr','full','dacf','gap')
T={
 'source_info':('Authorized source identity and exact range; not an observation.',{},[]),
 'observe':('Measure this requested domain/range. A candidate or absent detection is not evidence.',
    {'operation':{'type':'string','enum':OPS},'lo':{'type':'integer'},'hi':{'type':'integer'},
     'roi':{'type':'array','items':{'type':'integer'},'minItems':4,'maxItems':4},
     'offset':{'type':'integer','minimum':0},'limit':{'type':'integer','minimum':1,'maximum':64}},
     ['operation','lo','hi']),
 'delivery_request':('Get authorized native PNGs at these exact PTS via stock 0.6 tool.',
    {'pts':{'type':'array','items':{'type':'integer'},'minItems':1,'maxItems':4}},['pts']),
 'claim_verify':('Independently re-decode and verify current evidence IDs through the stock native verifier.',
    {'evidence_ids':{'type':'array','items':{'type':'string'},'minItems':1,'maxItems':4}},['evidence_ids']),
 'locate':('Submit an AKS-L request on the bound Timeline. No score without a separately authorized scorer.',
    {'request':{'type':'object'}},[]),
 'retrieve':('PrediLoom static capability matching. It is advisory, not a video observation.',
    {'form':{'type':'object'}},[]),
}

def text(x):return [{'type':'text','text':wire(x).decode()}]
def unique(items):
    d={}
    for k,v in items:
        require(k not in d,'duplicate JSON key')
        d[k]=v
    return d

class Tools:
    def __init__(self,path,grant,authorize,policy,pl=None,scorer_for=None,batch=False):
        self.stack=ExitStack()
        self.path=path
        self.grant=grant
        self.authorize=authorize
        self.policy=policy
        self.pl=pl
        self.scorer_for=scorer_for
        self.batch=batch
        self.task=self.media=self.cp=None
        self.ids={}
    def __enter__(self):return self
    def __exit__(self,*a):self.close()
    def close(self):
        self.stack.close()
        self.ids.clear()
        self.task=self.media=self.cp=None
    def start(self):
        require(self.authorize(self.grant) is True,'access revoked')
        if self.task is None:
            self.task,self.media=self.stack.enter_context(bind_analysis(self.path,self.grant,
                                      self.authorize,'D',True))
            configure(self.task,self.policy)
        self.task.guard()
    def native(self):
        if self.cp is None:
            grant=dict(task_id=self.grant.task,source=self.grant.source,scope='whole:stream0:v1')
            self.cp=route.LazyCheckpoint(self.path,grant,allowed_root=self.path.parent,enable=[],
                                share=True,lazy=True,key_hint=True,
                                authorize=lambda _:self.authorize(self.grant) is True)
            self.cp.plan=CurrentPlan(self.cp,self.media,[])
            self.stack.enter_context(self.cp)
            self.cp.live.direct=True
            try:
                with batched(self.batch):self.cp.live._open(grant)
            finally:self.cp.live.direct=False
            require(self.cp.live.clock_only,'native tool switched origin')
        require(self.cp._valid(self.cp.grant),'original grant expired')
        return self.cp.live
    def call(self,name,args):
        require(name in T and type(args) is dict and set(args)<=set(T[name][1])
                  and set(T[name][2])<=set(args),'unknown research tool or arguments')
        # Advisory queries and no-request capability inspection must not
        # force a video read, media clock, or EvidenWeft startup.
        if name=='retrieve' or (name=='locate' and 'request' not in args):
            require(self.authorize(self.grant) is True,'access revoked')
        else:self.start()
        if name=='source_info':
            q=text(dict(sha256=self.grant.source,stream=0,base=self.task.meta['time_base'],
                        first=self.task.pts[0],last=self.task.pts[-1],frames=len(self.task.pts),
                        checkpoint='PARTIAL',evidence='NOT_OBSERVED'))
        elif name=='locate':
            req=args.get('request')
            if req is None:
                q=text(dict(status='DISABLED' if self.scorer_for is None else 'ADMITTED',
                            evidence='NOT_OBSERVED'))
            else:
                require(type(req)is dict,'not an AKS-L request')
                req=json.loads(wire(req))
                span=req['span']
                require(type(span)is list and len(span)==2 and all(type(i)is int for i in span)
                        and self.task.pts[0]<=span[0]<span[1]<=self.task.pts[-1]+1,
                        'outside authorized Timeline')
                from aks_l import validate
                validate(req)
                require((req['sha256'],req['stream'],tuple(req['time_base']))==
                        (self.grant.source,0,tuple(map(int,self.task.meta['time_base'].split('/')))),
                        'wrong AKS-L media scope')
                scorer=self.scorer_for(self.task,req) if self.scorer_for else None
                proposal,_private=self.task.locate(req,scorer)
                q=text(dict(proposal,evidence='NOT_OBSERVED'))
        elif name=='retrieve':
            if self.pl is None:
                q=text(dict(status='DISABLED',evidence='NOT_OBSERVED',reason='no pinned PrediLoom checkout'))
            else:
                form=args.get('form',{})
                require(type(form)is dict and len(wire(form))<=8192,'invalid capability form')
                value=retrieve_capabilities({'query':wire(form).decode(),'limit':16},self.pl)
                require(value['advisory_only'] and not value['candidates'],'unexpected evidence claim')
                q=text(dict(value,evidence='NOT_OBSERVED'))
        elif name=='observe':
            op=args['operation'];lo=args['lo'];hi=args['hi'];roi=args.get('roi')
            require(type(op)is str and op in OPS and type(lo)is int and type(hi)is int and
                    (roi is None or type(roi)is list and len(roi)==4 and all(type(i)is int for i in roi)),
                    'invalid operation or source bounds')
            n=args.get('limit',24);start=args.get('offset',0)
            require(type(n)is int and 1<=n<=64 and type(start)is int and 0<=start<1000000,'page bounds')
            answer=self.task.observe(op,lo,hi,roi=roi)
            value=answer.pop('data');h=digest(value)
            # The research endpoint returns paginated extents, not a full raw
            # measurement/log payload to an observer. Never label as evidence.
            if op=='dacf':value=value['edges']
            elif op=='amr':value=value['candidate_pts']
            elif isinstance(value,dict):value=list(value.items())
            total=len(value) if isinstance(value,list) else 1
            if not isinstance(value,list):value=[value]
            page=value[start:start+n]
            require(len(wire(page))<=2<<20,'page exceeds research transport budget')
            q=text(dict(**answer,data=page,total=total,whole_result_sha256=h,next_offset=start+len(page) if start+len(page)<total else None))
        elif name=='delivery_request':
            ps=args['pts']
            require(type(ps)is list and 1<=len(ps)<=4 and all(type(p)is int for p in ps)
                    and len(set(ps))==len(ps) and all(p in self.task.pts for p in ps),'not exact authorized PTS')
            require(len(self.ids)+len(ps)<=64,'research original-delivery budget exhausted')
            q=self.native()._tool('delivery_request',pts=ps,reason='Exact authorized native frame for independent review')
            lead,*images=q
            matches=list(re.finditer(r'\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)',
                                     lead.get('text','')))
            require(len(matches)==len(images)==len(ps) and len(wire(q))<=18<<20,
                    'delivery did not return native receipts and images')
            native=self.cp.live
            cache=Path(native._folder.name)/'cache'/'active-journal-v3'
            journal,=cache.glob('*.jsonl')
            rows=[json.loads(line)for line in journal.read_text().splitlines()if line.strip()]
            row=next(r for r in reversed(rows)if r['event']=='delivery_request')
            goal=next(r for r in reversed(rows)if r['event']=='goal')
            require(row['task_id']==goal['task_id'] and
                    row['video_sha256']==goal['video_sha256']==self.grant.source,
                    'wrong native ledger')
            shapes=(self.task.meta['width'],self.task.meta['height'])
            for pt,m,b,f in zip(ps,matches,images,row['frames'],strict=True):
                o=int(m[2])
                require(int(m[1])==pt and 0<=o<len(self.task.pts) and self.task.pts[o]==pt
                        and b.get('mimeType')=='image/png','wrong native receipt')
                data=base64.b64decode(b['data'],validate=True)
                require(len(data)>=33 and data[:8]==bytes.fromhex('89504e470d0a1a0a') and data[12:16]==b'IHDR'
                       and struct.unpack('>II',data[16:24])==shapes,'not a native image')
                raw_png=f['png_sha256']; attachment=sha256(data).hexdigest()
                require((f['source_frame'],f['pts'],f['time_base'],f['evidence_id'],f['attachment_sha256'])==
                        (o,pt,self.task.meta['time_base'],m[3],attachment)
                        and bool(re.fullmatch('[0-9a-f]{64}',raw_png)),'included PNG has no native ledger chain')
                self.ids[m[3]]=(pt,o,raw_png,attachment)
        else:
            ids=args['evidence_ids']
            require(type(ids)is list and 1<=len(ids)<=4 and all(type(i)is str and i in self.ids for i in ids)
                    and len(set(ids))==len(ids),'unobserved evidence reference')
            q=self.native()._tool('claim_verify',evidence_ids=ids)
            raw,=q
            p=json.loads(raw['text'])
            require(p['video_sha256']==self.grant.source and p['source_integrity']=='verified'
                    and len(p['items'])==len(ids) and p['semantic_support']=='requires_independent_review',
                    'not an independent integrity result')
            for i,r in zip(ids,p['items'],strict=True):
                pt,o,seal_png,_attachment=self.ids[i]
                require(r['evidence_id']==i and r['integrity']=='verified' and
                       (r['frame']['pts'],r['frame']['source_frame'],r['frame']['time_base'])==
                       (pt,o,self.task.meta['time_base'])
                       and (r['width'],r['height'])==(self.task.meta['width'],self.task.meta['height'])
                       and r['original_sha256']==seal_png==r['redecoded_sha256'],'proof mismatch')
        if self.task is not None:self.task.guard()
        else:require(self.authorize(self.grant) is True,'access revoked')
        return q

def serve(path,grant,authorize,policy,*,pl=None,scorer_for=None,batch=False):
    with Tools(path,grant,authorize,policy,pl=pl,scorer_for=scorer_for,batch=batch) as tools:
        ready=False
        for line in sys.stdin:
            request_id=None
            try:
                require(len(line)<=1<<20,'oversize request')
                r=json.loads(line,object_pairs_hook=unique)
                require(type(r)is dict and r['jsonrpc']=='2.0','not a request')
                method=r['method'];request_id=r.get('id')
                if method=='notifications/initialized' and request_id is None:continue
                require(type(request_id)in(int,str),'missing request id')
                if method=='initialize':
                    require(not ready,'session already initialized')
                    ready=True
                    value=dict(protocolVersion='2025-11-25',capabilities={'tools':{}},
                           serverInfo=dict(name='visureach-shared-02-research-only',version='0.1'))
                elif method=='tools/list' and ready:
                    value=dict(tools=[dict(name=k,description=d,inputSchema={'type':'object',
                      'properties':p,'required':req,'additionalProperties':False})for k,(d,p,req) in T.items()])
                elif method=='tools/call' and ready:
                    a=r.get('params',{})
                    require(type(a)is dict and set(a)<=set(('name','arguments')),'wrong RPC parameters')
                    value=dict(content=tools.call(a['name'],a.get('arguments',{})))
                else:raise ValueError('method not supported')
                result=dict(jsonrpc='2.0',id=request_id,result=value)
            except (ValueError,KeyError,TypeError,RuntimeError,OSError,AssertionError,StopIteration):
                # Fail closed: discard the complete task, not just the output.
                result=dict(jsonrpc='2.0',id=request_id,error=dict(code=-32000,message='Research request rejected; task closed.'))
                print(wire(result).decode(),flush=True)
                break
            print(wire(result).decode(),flush=True)

def main():
    a=ArgumentParser()
    a.add_argument('media',type=Path);a.add_argument('case',choices=MEDIA)
    a.add_argument('--policy',choices=['stock','large','band'],default='stock')
    a.add_argument('--prediloom',type=Path,help='local host-controlled baseline-pinned checkout; offline only')
    a.add_argument('--batch',action='store_true',help='opt in to 0.6 nativeBatch for exact delivery only')
    r=a.parse_args()
    n=MEDIA[r.case]
    root=r.media.resolve(strict=True)
    p=(root/(n+'.mp4')).resolve(strict=True)
    require(p.is_relative_to(root) and seal(p)==PINS[n],'media observation not authorized')
    grant=Grant('shared-02-mcp-'+r.case,PINS[n],1)
    serve(p,grant,lambda g:g==grant,r.policy,pl=r.prediloom,batch=r.batch)
if __name__=='__main__':main()
