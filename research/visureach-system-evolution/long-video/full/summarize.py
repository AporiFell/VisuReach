"""Validate all paired crossings first. Group medians are descriptive (two repeats)."""
import json,sys
from pathlib import Path
from statistics import median
from collections import defaultdict
def read(p):
    return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def measures(r):
    m=r.get('mcp',{})
    arms=m.get('decoded',[])
    v=dict(wall_s=r['launch_wall'],cpu_incl_meter_s=r['cpu_with_monitor'],cpu_task_s=r['task']['cpu'],
      task_cpu_pct=100*r['task']['cpu']/r['task']['wall'],tree_peak_mib=r['tree_peak_rss']/2**20,
      logical_read_gib=r['task']['rchar']/2**30,physical_read_bytes=r['task']['read_bytes'],
      system_wait_s=r['system_iowait_delta'],ffmpeg_workers_max=r['peak_ffmpeg_workers'],
      ffmpeg_threads_max=r['ffmpeg_max_threads'],analysis_decoded=sum(z['decoded'] for z in r['legs']),
      analysis_emitted=sum(z['emitted'] for z in r['legs']))
    if arms:
        assert len(arms)>=2 and all(a['errors']==0 and a['decoded']>0 for a in arms)
        assert arms[-1]['encoded']==1 and arms[-1]['seconds'] is None
        assert m['originals']==1 and 'png_hit' not in m['starts']
        assert r['verification']['sha256_rgb']==r['attestation']['rgb']
        assert r['verification']['pts']==r['attestation']['pts']
        k=r['measurement']
        n=k['full_frames']
        assert n==k['relation_frames']==k['dacf_frames']==r['clock']['frames']==k['dacf_edges']+1
        assert k['fine_support_frames']==sum(w['frames']for w in r['local'])
        assert sum(z['emitted'] for z in r['legs'] if z['lane']=='legacy-index')==n
        assert sum(z['emitted'] for z in r['legs'] if z['lane']=='roi-rgb')==sum(w['emitted'] for w in r['local'])
        assert sum(z['emitted'] for z in r['legs'] if z['lane']=='global-bgr')+r['reuse'].get('physical',{}).get('global_hits',0)==2*n
        assert all(x['label'] in ('grid','full','dacf','fine','relations','original+verify') for x in r['stages'])
        for label in ('grid','full','dacf','fine','relations','original+verify'):
            for unit in ('wall','cpu'):v[label+'_'+unit+'_s']=sum(s[unit] for s in r['stages'] if s['label']==label)
        v.update(delivery_decoded=sum(a['decoded'] for a in arms[:-1]),proof_decoded=arms[-1]['decoded'],
                 combined_decoded=v['analysis_decoded']+sum(a['decoded'] for a in arms),
                 original_delivered=m['originals'],proof_png=arms[-1]['encoded'],
                 seek_attempt=m['starts'].count('seek_attempt'),seek_accepted=m['starts'].count('seek_accepted'),
                 fallback=m['starts'].count('seek_attempt')-m['starts'].count('seek_accepted'),
                 global_frames=n,roi_frame_uses=k['fine_support_frames'],relation_roots=k['relation_roots'],
                 evolution=k['evolution_records'],windows=k['full_windows'])
    else:
        n=r['stream']['source_frame_count']
        assert n==r['raster_count']==v['analysis_decoded']==v['analysis_emitted']
        if r['mode']=='dacf':assert r['edges']==n-1
        v.update(op_wall_s=r['operation']['wall'],op_cpu_s=r['operation']['cpu'],
                 probe_wall_s=r['probe']['wall'],probe_cpu_s=r['probe']['cpu'])
    return v
def summarize(files):
    grouped=defaultdict(list)
    for fname in files:
        for r in read(fname):
            assert r['status']=='complete', 'stopped runs cannot enter a contrast'
            grouped[r['video']].append(r)
    for name,b in grouped.items():
        assert [r['order'] for r in b]==list(range(4))
        modes=[r['mode'] for r in b]
        assert modes in (['decode','dacf','dacf','decode'],['separate','lease','lease','separate'])
        if modes[0]=='decode':
            assert b[1]['edge_sha256']==b[2]['edge_sha256'] and all(r['stream']==b[0]['stream'] for r in b)
        else:
            assert len({r['normalized'] for r in b})==1
            assert all(r['checks']==b[0]['checks'] for r in b)
        stats=[measures(r) for r in b]
        def med(i,j):
            return {k:round(median((v,stats[j][k])),6)for k,v in stats[i].items()}
        yield dict(video=name,medians={modes[0]:med(0,3),modes[1]:med(1,2)},
            second_minus_first=[{k:round(stats[b][k]-stats[a][k],6) for k in ('wall_s','cpu_incl_meter_s','tree_peak_mib')}
                             for a,b in ((0,1),(3,2))])
if __name__=='__main__':print(json.dumps(list(summarize(sys.argv[1:])),indent=2))
