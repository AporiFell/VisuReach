"""Freeze metadata-only cohorts from authorized local release annotations.

This planner does not grade QA; route predictions to the matching pinned
upstream implementation in protocols.json. It writes no annotation text.
"""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path, PurePosixPath

STUDY = Path(__file__).with_name('protocols.json')

def stable(s):
    return hashlib.sha256(s.encode()).hexdigest()

def verified_relative(value):
    p=PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or '\\' in value or not p.parts:
        raise ValueError('unsafe official media key')
    return p.as_posix()

def freeze(dataset, annotations, exclusions):
    rows=defaultdict(set)
    sources=[]
    if dataset=='LongVideoBench':
        salt='URO-03:LongVideoBench:validation:'
        if annotations.name!='lvb_val.json' or not annotations.is_file():
            raise ValueError('supply the official lvb_val.json')
        raw=annotations.read_bytes()
        sources.append({'file':annotations.name,'sha256':hashlib.sha256(raw).hexdigest()})
        for r in json.loads(raw):
            rows[verified_relative(r['video_id'])].add(str(r['id']))
    elif dataset=='MLVU':
        salt='URO-03:MLVU:dev:'
        names=['plotQA','needle','ego','count','order','anomaly_reco','topic_reasoning','sub_scene','summary']
        if not annotations.is_dir():
            raise ValueError('supply official MLVU-Dev MLVU/json directory')
        for i,name in enumerate(names,1):
            task=f'{i}_{name}'
            p=annotations/f'{task}.json'
            raw=p.read_bytes()
            checksum=hashlib.sha256(raw).hexdigest()
            sources.append({'file':p.name,'sha256':checksum})
            for j,r in enumerate(json.loads(raw)):
                media=r['video']
                rows[verified_relative(f'{task}/{media}')].add(f'{task}:{j}')
    else:
        raise ValueError('use videomme_sample.py for Video-MME')
    population=sorted(rows)
    choices=sorted((v for v in population if v not in exclusions),key=lambda v:stable(salt+v))[:20]
    if len(choices)!=20:
        raise ValueError('fewer than 20 unique eligible source IDs')
    protocol=json.loads(STUDY.read_text())[dataset]
    return dict(benchmark=dataset,dataset_revision=protocol['revision'], split=protocol['split'],
                annotations=sources,canonical_videos=len(rows),excluded=sorted(exclusions),
                sample_videos=len(choices),sample_questions=sum(len(rows[v]) for v in choices),
                full_dataset=False,state='planned_only_no_media_or_qa_verified',
                selection=[dict(video_id=v,questions=sorted(rows[v])) for v in choices])

def main():
    p=argparse.ArgumentParser()
    p.add_argument('dataset',choices=['LongVideoBench','MLVU'])
    p.add_argument('annotations',type=Path)
    p.add_argument('--exclude',type=Path,help='JSON array of already used source IDs, not question IDs')
    p.add_argument('--local-revision',required=True,help='asserted revision of your authorized local copy')
    args=p.parse_args()
    if args.local_revision!=json.loads(STUDY.read_text())[args.dataset]['revision']:
        raise ValueError('wrong official release revision')
    remaining=args.exclude and json.loads(args.exclude.read_text()) or []
    if type(remaining) is not list or not all(type(v) is str for v in remaining):
        raise ValueError('expected an exclusion list of source IDs')
    print(json.dumps(freeze(args.dataset,args.annotations,set(remaining)),indent=2))

if __name__=='__main__':
    main()
