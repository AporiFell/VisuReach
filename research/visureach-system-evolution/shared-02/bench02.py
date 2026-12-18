"""Private benchmark. Comparison uses guarded same-source workers and actual Node proof RPCs."""
from argparse import ArgumentParser
import json,os,sys,time,tempfile
from pathlib import Path
import random
import bench as prior
from closure import Grant,digest,wire
from planner import require
from run import decode_meter,delta,stats
from proof import proof_natural
from media02 import bind_analysis,proof_bound
from retention02 import configure,Bands
from telemetry02 import timeline

# Frozen before any timed holdout run: one public archival member, distinct
# from #298/#381/#644 and not in inherited public research results.
prior.MEDIA={**prior.MEDIA,'H02':'026dzf-vc5g'}
prior.PINS={**prior.PINS,'026dzf-vc5g':'72a386d17777f8adfea283d89b8077346226757e066466a558c76777fa04b68b'}

CASES={
 'D0':('D',False,'stock'),
 'D1':('D',True,'stock'),
 'D2':('D',True,'large'),
 'D3':('D',True,'band'),
 'C0':('C',False,'stock'),
 'CD':('C',True,'stock'),
 'E0':('E',False,'stock'),
}
def rounds_for(n,alt=False):
    it=prior.trajectory(n,None)
    rng=random.Random(19202)
    selected=None
    for k,(name,a,b) in enumerate(it,1):
        if k==9 and alt:
            # This is outside the execution task. A query is drawn only when
            # its own round arrives; nothing predicts the ninth round in prep.
            selected=rng.randrange(n//3,2*n//3)
        if selected is not None and k in (9,10):
            a,b=selected,selected+13
        yield name,a,b

def out(**x):print(wire(x).decode(),flush=True)

def worker(a,mode):
    begin=stats()
    lane,use_clock,policy=CASES[mode]
    name=prior.MEDIA[a.case]
    src=(a.media/(name+'.mp4')).resolve(strict=True)
    grant=Grant('shared-02-'+a.case,prior.PINS[name],1)
    events=[]
    with tempfile.TemporaryDirectory() as d:
        meter,decode,logs=decode_meter(Path(d),src)
        with timeline(events),meter,bind_analysis(src,grant,lambda g:g==grant,lane,use_clock,screen=not a.no_screen) as (task,media):
            if task.shared and lane!='E':configure(task,policy)
            out(kind='prepare',binding=task.binding,frames=len(task.pts),case=a.case,profile=mode,
                source=task.meta['sha256'],cost=delta(begin),native_probe=task.probe)
            for k,(op,i,j) in enumerate(rounds_for(len(task.pts),a.alt),1):
                if k>a.rounds:break
                st=stats();logi=len(logs)
                at=(task.pts[i],task.pts[j])
                q=task.observe(op,*at);data=q.pop('data')
                require(q['status']=='COMPUTED','unexpected tool output')
                result=digest(data)
                count=len(data) if op not in ('amr','dacf') else len(data['candidate_pts' if op=='amr' else 'edges'])
                z=task.shared.snapshot() if task.shared else {}
                if task.shared and isinstance(task.shared.gray,Bands):
                    z['retention']=dict(task.shared.gray.stats,known_ordinals=len(task.shared.gray.known))
                out(kind='round',k=k,query=[op,*at],result=result,data_rows=count,receipt=q,retention=z,
                    decode=decode(logi),cost=delta(st),cumulative=delta(begin))
                del data
                if k==1 and not a.no_proof:
                    st=stats();task.guard()
                    value=proof_bound(src,task,media) if media else proof_natural(src,task.meta,task.clock)
                    task.guard()
                    out(kind='proof',k=k,proof=value,cost=delta(st),cumulative=delta(begin))
                if k==1 and mode=='CD' and a.rounds>1:
                    st=stats();handoff=task.promote('D')
                    out(kind='promotion',k=k,cost=delta(st),cumulative=delta(begin),handoff=handoff)
            records=dict(operations=events,index=media.events if media else [])
        out(kind='done',cost=delta(begin),analysis=decode(),**records)

def main():
    parser=ArgumentParser()
    parser.add_argument('media',type=Path);parser.add_argument('case',choices=prior.MEDIA)
    parser.add_argument('lanes',help='comma separated profile sequence')
    parser.add_argument('--limit',type=int,default=460);parser.add_argument('--rounds',type=int,default=10)
    parser.add_argument('--worker',action='store_true');parser.add_argument('--no-proof',action='store_true')
    parser.add_argument('--no-screen',action='store_true');parser.add_argument('--alt',action='store_true')
    a=parser.parse_args()
    if a.worker:
        a.alt=os.environ.get('S2_ALT')=='1'
        os.sched_setaffinity(0,{1,2,3,4});worker(a,a.lanes);return
    prior.__file__=__file__
    os.environ['S2_ALT']='1' if a.alt else '0'
    top=os.sched_getaffinity(0)
    require({0,1,2,3,4}<=top,'missing reviewed core set')
    os.sched_setaffinity(0,{0})
    for lane in a.lanes.split(','):
        q=prior.supervise(a,lane)
        q['random_revisit']=a.alt
        out(**q)
        print(a.case,lane,q['status'],round(q['sampled']['wall'],3),file=sys.stderr,flush=True)
        require(q['status']=='complete','benchmark arm incomplete')

if __name__=='__main__':main()
