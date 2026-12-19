"""Offline reconciliation. The deployed runtime never imports this module."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRODUCT = ROOT/'video_observer_offline060'
DATA = HERE/'results'
PRIOR = HERE.parent/'shared-03/results'
BASE = '78c402cb3aa24ed50a52065d89efbbeb21331202'
CODE = '994526a13e8d3fcf534314bea3b934f69a45e9b3'
MIB = 1<<20
ORDER = ['644:F','381:B','H04:D1','298:G','644:D1','H04:G','644:B']


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def seal(path):
    return sha256(path.read_bytes()).hexdigest()


def check_package(package):
    pins = json.loads((PRODUCT/'python/shared04/runtime.json').read_text())
    sources = list(PRODUCT.glob('*.js')) + list((PRODUCT/'python/shared04').glob('*.py'))
    sources += [PRODUCT/'python/shared04/runtime.json',ROOT/'package.json',PRODUCT/'package.json']
    for path in sources:
        assert seal(package/path.relative_to(ROOT)) == seal(path)
    assert all(seal(package/p)==pin for p,pin in pins.items())
    research = {str(p.relative_to(package)) for p in (package/'research').rglob('*') if p.is_file()}
    assert research == {p for p in pins if p.startswith('research/')}
    assert all(p.endswith('.py') and '/results/' not in p for p in research)
    assert not any(p.suffix in ('.hashes','.jsonl','.mp4','.pyc') for p in package.rglob('*'))


def historical():
    inputs = [PRIOR/'certify.jsonl']
    refs = {v['case']:v for v in read(inputs[0])}
    for case in ('298','381','644'):
        inputs.append(PRIOR/(case+'.jsonl'))
        arm, = [r for r in read(inputs[-1]) if r['lane']=='A']
        refs[case]['answers'] = [[*r['query'],r['result'],r['receipt']['accounting']]
                                  for r in arm['events'] if r['kind']=='round']
        if case!='298':
            inputs.append(PRIOR/('mcp.json' if case=='381' else 'mcp644.json'))
            refs[case]['plugin'] = json.loads(inputs[-1].read_text())['arms'][0]
    chosen, verified = read(DATA/'H04.jsonl')
    assert all(verified[k] == v for k,v in chosen.items() if k!='kind')
    assert verified['range_payload'] < 32*MIB
    assert verified['sha256'] not in {v['source'] for v in refs.values()}
    refs['H04'] = json.loads((DATA/'H04-oracle.json').read_text())
    assert refs['H04']['source']==verified['sha256'] and refs['H04']['base']==BASE
    return refs,inputs


def validate(row, reference=None):
    info, proof, steps = row['open'],row['proof'],row['steps']
    n = info['source_frames']
    assert info['requested']==row['profile'] and info['checkpoint']=='PARTIAL'
    fallback = row['case']=='VFR11' and row['profile']=='F'
    assert info['profile'] == ('D1' if fallback else row['profile'])
    assert info['catalogue']=='NOT_COMPUTED' and not info['reused_index']
    assert info['evidence']=='NOT_OBSERVED' and proof['integrity']=='verified'
    assert proof['semantic']=='requires_independent_review'
    assert len(proof['originals'])==len(proof['attachments'])==2
    assert all(re.fullmatch('[a-f0-9]{64}',v) for v in proof['originals']+proof['attachments'])
    assert [s['k'] for s in steps]==list(range(1,13))
    answers = [s['answer'] for s in steps]
    assert [s[0] for s in answers]==['R0','R0','R0','R3','R4','amr','dacf']+['R0']*5
    assert all(type(s[1]) is type(s[2]) is int and info['first']<=s[1]<s[2]<=info['last']
               and re.fullmatch('[a-f0-9]{64}',s[3]) for s in answers)
    assert answers[0][1:3]==proof['addresses']
    assert answers[6][1:3]==[info['first'],info['last']]
    assert steps[6]["total"] == answers[6][-1]["edges"] == n-1 and row["retained"]["scan_frames"] == n
    for i in (1,9):
        assert answers[i-1][:4]==answers[i][:4] and answers[i][-1]['new']==0
    events = row['events']
    fused = info['profile'] in ('F','G')
    assert not any(e['kind'].startswith('reference') for e in events)
    scans = [v for v in events if v['kind'] in ('fused','seals')]
    s, = scans
    assert s['frames']==n and (s['kind']=='fused')==fused
    if fused:
        assert s['packet_clock_checked'] and s['keys']==row['keys']
        assert s['gray_bytes']==0 if info['profile']=='F' else 0<s['gray_bytes']<=96*MIB
    if reference:
        assert reference['answers']==answers and reference['source']==info['video_sha256']
        assert reference['frames']==n and reference.get('binding',reference.get('clock'))==info['clock']
        assert reference['keys']==row['keys'] and reference['bgr']==s['bgr']
        if 'plugin' in reference:
            assert all(proof[k]==reference['plugin'][k] for k in ('attachments','originals'))
    d=row['decode']
    assert d['clock']==int(not fused) and len(d['png'])==3 and n in d['analysis']
    assert d['total']==sum(sum(d[k]) for k in ('analysis','seek','png'))
    assert all(x>0 for k in ('analysis','seek','png') for x in d[k])
    seeks=[e for e in events if e['kind']=='bounded']
    assert [e['decoded'] for e in seeks]==d['seek']
    assert all(not e['reject'] and e['decoded']<=e['cap']['frames']<=1536 and
               e['packets']<=e['cap']['packets'] for e in seeks)
    failed = [e for e in events if e['kind']=='fusion_fallback']
    assert bool(failed)==fallback
    assert not seeks if info['profile']=='D1' else (bool(seeks) or row['case']=='298')
    assert all(0 < e['windows'] <= 8 and 0 < e['requested'] <= 96 and
               e['cap']['packets']==e['cap']['frames']+24*e['windows'] for e in seeks)
    assert d['analysis'].count(n)==1+len(failed)
    assert all(row['peaks'][k]>0 for k in ('rss','pss','disk','samples'))
    assert 0<row['opened']<steps[0]['elapsed']<=row['verified']<steps[1]['elapsed']
    assert all(x['elapsed']<y['elapsed'] for x,y in zip(steps,steps[1:]))
    assert steps[-1]['elapsed']<row['cost']['wall'] and row['cost']['cpu']>0
    return [answers,s['bgr'],info['clock'],row['keys'],proof]


def metrics(r):
    return [r['cost']['wall'],r['cost']['cpu'],*(r['peaks'][k]/MIB for k in ('rss','pss','disk')),
            r['decode']['total']]


def dominates(x,y):
    comparisons=list(zip(metrics(x),metrics(y)))
    return all(a<=b for a,b in comparisons) and any(a<b for a,b in comparisons)


def render(groups):
    front={}
    table=['# 产品冷启动与完整请求','',
        '单位为秒、MiB 和解码帧次。每格一次，首轮核验从启动前计时。墙钟包含关闭和子进程退出。'
        '全部测量都使用新进程及空目录。FFprobe 全帧遍历单列次数。','',
        '|片源|请求→实际|打开|首轮核验|总墙钟|CPU|RSS|PSS|临盘|块读|块写|全帧探测|分析 FFmpeg|有界 Seek|原图|总解码|',
        '|---|---|'+'---:|'*14]
    stages=['','## 逐轮累计时间','',
            'R1 包含两张原图的批量交付与独立核验。R7 请求完整 DACF。R12 后还有关闭和退出。','',
            '|片源|路径|'+'|'.join(f'R{i}' for i in range(1,13))+'|','|---|---|'+'---:|'*12]
    for case,rows in groups.items():
        front[case]=[r['profile'] for r in rows if not any(dominates(q,r) for q in rows)]
        for r in rows:
            d=r['decode']
            path=r['profile']+'→'+r['open']['profile']
            vals=[r['opened'],r['verified'],*metrics(r)[:-1],r['cost']['read']/MIB,r['cost']['write']/MIB]
            counts=[d['clock'],sum(d['analysis']),sum(d['seek']),sum(d['png']),d['total']]
            table.append(f'|{case}|{path}|'+'|'.join(f'{v:.2f}' for v in vals)+'|'+'|'.join(map(str,counts))+'|')
            times=[r['verified']]+[s['elapsed'] for s in r['steps'][1:]]
            stages.append(f'|{case}|{path}|'+'|'.join(f'{v:.3f}' for v in times)+'|')
    table+=['','## 每源 Pareto 前沿','',
        '用未取整的总墙钟、CPU、RSS、PSS、临盘、分析与原图解码总帧次同时最小化。'
        '单路径烟测不作相对排序。计数含实际失败尝试及解码器预读，不含单列的 FFprobe。','']
    table.extend('- '+case+'　'+(' / '.join(front[case]) if len(rows)>1 else '单路径') for case,rows in groups.items())
    return '\n'.join(table+stages)+'\n',front


def check(folder):
    primary=read(folder/'joint.jsonl')
    secondary=read(folder/'fallback.jsonl')
    assert [r['case']+':'+r['profile'] for r in primary]==ORDER
    assert [(r['case'],r['profile']) for r in secondary]==[(v,m) for v in ('VFR7','VFR11') for m in ('F','D1')]
    refs, historical_files = historical()
    groups, signatures = {},{}
    for r in primary+secondary:
        case=r['case']
        result=validate(r,refs.get(case))
        assert signatures.setdefault(case,result)==result
        groups.setdefault(case,[]).append(r)
    controls=read(folder/'controls.jsonl')
    tests={v['test']:v for v in controls}
    assert len(tests)==len(controls)==9
    for name in ('cfr','vfr','offset','other'):
        assert tests[name]['reference_equal']
    assert set(tests['cfr']['answers'])=={'R0','R1','R3','R4','E','spatial','amr','full','gap','dacf'}
    assert tests['seek_rejected']['walk_equal'] and tests['packet_drift']['compatibility_equal']
    assert tests['packet_drift']['discarded'] and tests['seek_rejected']['reason']=='decoder_version'
    assert tests['native']['resampled']==2 and tests['native']['proof']['integrity']=='verified'
    assert tests['deadline']['clean'] and tests['revision']['closed']
    native=tests['native']
    assert native['catalogue_wave_equal'] and not native['promotion_reprobes']
    assert native['locator']=='disabled' and native['source_isolation'] and native['goal_isolation']
    assert native['prediloom']=='0bd19d3258cf3cb8a5f3632ff0606e83b3207a9ff9ef5c2f58a40f1a6fbb98a1'
    life=json.loads((folder/'lifecycle.json').read_text())
    assert life==dict(aborted=True,overlap_rejected=True,retry=True,concurrent_sessions=2,
                      private_roots=True,revoked=True,disposed=True,remaining_workers=0)
    scope=json.loads((folder/'scope.json').read_text())
    assert scope['contracts']==dict(test_contract=12,test_engine=18,test_sampling=5,test_host=13)
    assert scope['plugin']==dict(duplicate_pts_rejected=True,ungranted_path_rejected=True,
        exclusion_is_local=True,independent_originals=2,pagination=True,partial_dacf_rejected=True)
    assert scope['catalogue']==dict(same_path_exact=True,relocated_equal_except_path=True,
        normalized_sha256='11ce92a1847422194d7786d7dd85586848753e1d9f1ebf540afcdb5532337213',
        nominations=96)
    table, front=render(groups)
    metadata=dict(phase='Shared-04',engineering='PASS / scoped offline product integration',
        architecture='FROZEN',semantic_qa='NOT_RUN',qcsf6='PARTIAL',paid_model_calls=0,release=False,
        baseline=BASE,measured_product=CODE,ew='323df669bb806984e18c25b3a75756504d646491',
        pl='9e212088c930bce2e02d24ef74dbc337ab0a0726',
        decision_contract_tests=sum(scope['contracts'].values()),plugin_controls=len(controls),
        profiles=['D1','B','F','G'],precalibrated_sources_required=False,
        quantitative_scope='one run per source/profile, actual packaged stdio plugin',
        caveats=['Linux offline opt-in','sampled memory and disk peaks','FFprobe passes separate',
                 'AKS-L scorer disabled','No semantic verdict from image integrity'],
        next_work=['AKS-L formal acceptance','model CoT evaluation','academic QA'],
        natural_tasks=len(primary),natural_queries=12*len(primary),natural_verified_originals=2*len(primary),
        natural_frames=sum(x['open']['source_frames'] for x in primary),
        natural_sources=len(set(x['case'] for x in primary)),
        adjacent_edges=sum(x['steps'][6]['total'] for x in primary),vfr_requests=len(secondary),
        pareto={k:v for k,v in front.items() if len(groups[k])>1},
        environment=dict(linux='x86_64',processor='AMD EPYC 9V74',git='2.56.1',python='3.12.16',node='24.24.0',npm='11.21.3',
                         ffmpeg='7.1.6-0+deb13u1',cpu_affinity=[5,6,7,8],sample_ms=100))
    return table,metadata,historical_files


def main():
    if not __debug__:
        raise RuntimeError('assertions required')
    cli=argparse.ArgumentParser()
    flags=cli.add_mutually_exclusive_group()
    flags.add_argument('--write',action='store_true')
    flags.add_argument('--replay',type=Path)
    args=cli.parse_args()
    folder=args.replay or DATA
    table,manifest,prior=check(folder)
    if args.replay:
        assert folder.resolve()!=DATA.resolve()
        for file in ('joint.jsonl','fallback.jsonl'):
            for a,b in zip(read(folder/file),read(DATA/file),strict=True):
                assert a['open']==b['open'] and a['proof']==b['proof']
                assert [step['answer'] for step in a['steps']]==[step['answer'] for step in b['steps']]
        for a,b in zip(read(folder/'controls.jsonl'),read(DATA/'controls.jsonl'),strict=True):
            # The full native digest includes the temporary input path. scope04 separately
            # checks wire identity across engines and relocation of that specific field.
            if a['test']=='cfr':
                for item in a,b:
                    assert re.fullmatch('[a-f0-9]{64}',item['answers'].pop('full'))
            assert a==b
        (folder/'TABLES.md').write_text(table)
        print('Replay verified',manifest['pareto'])
        return
    if args.write:
        (DATA/'TABLES.md').write_text(table)
    assert (DATA/'TABLES.md').read_text()==table
    pins=json.loads((PRODUCT/'python/shared04/runtime.json').read_text())
    assert all(seal(ROOT/p)==pin for p,pin in pins.items())
    files=[p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts
           and p.name!='CHECKPOINT.json']
    assert all(f.suffix in ('.py','.sh','.md','.jsonl','.json','.mjs','.txt') for f in files)
    assert all(b'/workspace/' not in f.read_bytes() and b'data:image/' not in f.read_bytes()
               and b'X-Amz-' not in f.read_bytes() for f in DATA.rglob('*') if f.is_file())
    files += [PRODUCT/'README.md',PRODUCT/'docs/SHARED04.md',
              HERE.parent/'aks-l-qcsf/test_contract.py',HERE.parent/'aks-l-qcsf4/test_engine.py',
              HERE.parent/'aks-l-qcsf5/test_host.py',HERE.parent/'aks-l-qcsf5/test_sampling.py',
              HERE.parent/'shared-02/heldout02.py',
              ROOT/'package.json',PRODUCT/'package.json',*PRODUCT.glob('*.js'),
              *(PRODUCT/'python/shared04').glob('*.py'),PRODUCT/'python/shared04/runtime.json',*prior]
    manifest['sha256_by_file']={str(f.relative_to(ROOT)):seal(f) for f in sorted(files)}
    checkpoint=HERE/'CHECKPOINT.json'
    if args.write:
        checkpoint.write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
    assert json.loads(checkpoint.read_text())==manifest
    print(manifest['engineering'],manifest['pareto'],'QCSF-6 PARTIAL')


if __name__=='__main__':
    main()
