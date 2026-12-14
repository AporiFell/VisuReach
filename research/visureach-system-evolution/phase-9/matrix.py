"""Bounded serial workload matrix. No media inputs or package installation."""
import argparse
import json
from pathlib import Path
import traceback
from observe import Lab, queries


def primary():
    for i,(name,mode) in enumerate([('vfr','classic'),('short','classic'),('long','classic'),
                                   ('multi','classic'),('noduration','classic'),('noduration','demand'),
                                   ('short','full'),('short','demand')]):
        arms=['original','clock']
        if name=='vfr':
            arms+=['truncate','stale','limit']
        yield 'clock-'+name+'-'+mode,arms[::1 if i%2==0 else -1],dict(name=name,mode=mode,indices=[1])
    arms=['original','export','entries']
    for i,name in enumerate(['text','large','swap','bad','short','auto','change']):
        q=queries(16 if name in ['text','large'] else 3)
        if name=='auto':
            q=[dict(x,channel='auto') for x in [queries(16)[5],queries(16)[9],queries(16)[0]]]
        if name=='change':
            q=q[:1]
        yield 'sub-'+name,arms[i%3:]+arms[:i%3],dict(name='text' if name in ('auto','change') else name,
                                                     requests=q,change=name=='change')


def decoding():
    for i,(label,indices) in enumerate([
        ('single',[1011]),('dense',[906,900,905,904,903,901,902,907]),
        ('cluster',[312,311,310,309,990,991,992,993]),('sparse',[3,165,310,500]),
        ('wide',[310,1170]),('near',[910,940]),('vfr',[1,4,9,11])]):
        arms=['original','batch','group']
        yield 'decode-'+label,arms[i%3:]+arms[:i%3],dict(name='vfr' if label=='vfr' else 'long',indices=indices)
    for label in ['decode-drop','cancel']:
        yield label,['group'],dict(name='long',indices=[910,940])
    yield 'joint',['original','combined'],dict(name='text',mode='classic',indices=[1,3,5,7],requests=queries(8))
    yield 'joint-demand',['combined','original'],dict(name='text',indices=[1,3,5,7],requests=queries(8))


def boundary():
    # Hold the first PTS and the position within the GOP fixed.
    for gap,arms in [(4,['batch','original']),(6,['original','batch']),
                     (8,['group','batch','original'])]:
        yield 'decode-gap'+str(gap),arms,dict(name='long',indices=[910,910+gap*10])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['primary','decoding','boundary'])
    for arg in ('root','out','ew','pl'):
        parser.add_argument(arg,type=lambda x:Path(x).resolve())
    parser.add_argument('--only',nargs='+')
    a=parser.parse_args()
    lab=Lab(a.root,a.out,a.ew,a.pl)
    errors=0
    for label,arms,kw in {'primary':primary,'decoding':decoding,'boundary':boundary}[a.stage]():
        if a.only and label not in a.only:
            continue
        results=[]
        for arm in arms:
            try:
                results.append(lab.run(label,arm,**kw))
            except Exception:
                errors+=1
                print(label,arm,traceback.format_exc(),flush=True)
        if len({(r.get('signature'),r.get('expected'),r['registry']) for r in results})!=1:
            print('MISMATCH',label,flush=True)
            errors+=1
    if errors:
        raise SystemExit(1)


if __name__=='__main__':
    main()
