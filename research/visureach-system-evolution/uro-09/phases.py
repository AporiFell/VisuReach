"""Export only fixed-label numeric stages from private reference runs."""
import json,sys
from pathlib import Path

def rows(folder):
    for i in range(14):
        v=json.loads((folder/('13-replacement.json' if i==13 and (folder/'13-replacement.json').is_file() else f'{i}.json')).read_bytes())
        if v['status']!='complete':
            continue
        q=v['request']
        detail=q['details']
        labels={'grid','full','dacf','relations','fine','original+verify'}
        stages=[]
        for r in q['stages']:
            assert r['label'] in labels and all(isinstance(x,(int,float))for k,x in r.items() if k!='label')
            stages.append(r)
        yield dict(index=i,by_stage=stages,spatial=detail['spatial'],
            relation_rows=detail['relation_rows'],nomination_counts=detail['nominations'],
            native_dimensions=detail['dimensions'],plan_counts=detail['plans'],
            inapplicable_dacf_links=detail['inapplicable_links'],
            system_iowait=v['system_iowait_delta'],pss_poll_s=v['pss_period_s'],rss_poll_s=v['sample_period_s'])
if __name__=='__main__':
    for row in rows(Path(sys.argv[1])):print(json.dumps(row,allow_nan=False,separators=(',',':')))
