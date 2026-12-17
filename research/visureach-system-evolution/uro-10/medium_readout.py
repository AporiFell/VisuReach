"""Offline #381 study summary: exact comparable stages only, never root-progress speed."""
import argparse,json
from pathlib import Path
from statistics import median

def read(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def compute(rows,prefix,stages):
    assert [r['arm'] for r in rows]==['joint','381-C'][:len(rows)]
    assert all(r['case']=='381' and r['deadline']==510 and r['frames']==8112 for r in rows)
    if len(rows)==2:assert rows[0]['end_ns']<=rows[1]['start_ns']
    assert prefix['support']==93 and prefix['roots']==288 and prefix['total']==27881
    runs=prefix['runs']
    assert [r['reuse'] for r in runs]==[False,True,True,False]
    assert all(r['seals']==runs[0]['seals'] and len(r['seals'])==288 for r in runs)
    assert all(r['source_sha']==prefix['source'] for r in rows)
    assert all(x.get('source',prefix['source'])==prefix['source'] for x in stages)
    assert all(x.get('windows',12)==12 and x.get('frames',8112)==8112 for x in stages)
    common={}
    for stage in ('full','dacf'):
        records=[z for z in stages if z.get('stage')==stage]
        matched=(len(records)==2 and [x['label'] for x in records]==[0,1]
                  and records[0]['hashes']==records[1]['hashes'])
        costs=[[q for q in r['phases']if q['label']==stage]for r in rows]
        if matched:
            assert len(costs)==2 and all(len(q)==1 for q in costs)
            this,that=(q[0]for q in costs)
            common[stage]=dict(status='matched stage only',sealed_files=records[0]['hashes'],
                    seconds=dict(wall=[this['wall'],that['wall']],cpu=[this['cpu'],that['cpu']]),
                    wall_saved_s=this['wall']-that['wall'],cpu_saved_s=this['cpu']-that['cpu'],
                    pss_phase_mib=[v/2**20 if v is not None else None
                                   for r in rows for v in [r['phase_pss'].get(stage+':dispatch:'+stage)]])
        else:
            common[stage]=dict(status='no equal fully returned stage pair',
                   reason='one or both seals absent' if len(records)<2 else 'seal mismatch',
                   observed_seals=records)
    return dict(status='stopped requests are right censored; no whole-request delta' if any(
            r['status']!='complete'for r in rows) else 'validate natural complete reference before any wall comparison',
        planned_roots=27881,
        overview=[dict(arm=r['arm'],status=r['status'],reason=r['cause'],wall=r['wall'],cpu=r['cpu'],
             stage=r['stage'],tree_peak=r['tree_peak'],disk_peak_bytes=r['disk_peak_bytes'],
             roots_checkpointed=(r.get('censored_progress') or {}).get('pairs_done'),
             original_independently_verified=r.get('full_verified',False))for r in rows],
        equal_root_diagnostic=dict(roots=288,prefix_frame_support=93,ablation='exact PairLK memo over recipe-compatible R0 and base tracks',
                result='same per-root ordered ranking, observation and witnesses; R1 not in this prefix, no global E join, spatial or verification',
                runs=[dict(reuse=r['reuse'],wall_s=r['stats']['wall_ns']/1e9,cpu_s=r['stats']['cpu_ns']/1e9,
                    compatible_LK_hits=r['stats'].get('reuse_lk_calls',0))for r in runs]),
        complete_verified_stages=common)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('rows',type=Path);p.add_argument('prefix',type=Path);p.add_argument('stage_seals',type=Path)
    a=p.parse_args()
    print(json.dumps(compute(read(a.rows),json.loads(a.prefix.read_bytes()),read(a.stage_seals)),allow_nan=False,indent=2))
