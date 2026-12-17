"""Sanitize stage-edge memory residency without exporting smaps addresses or pids."""
import json,sys
from pathlib import Path
if __name__=='__main__':
    fields=('Rss','Pss','Pss_Anon','Pss_File','Private_Clean','Private_Dirty','self_hwm_kib')
    phases=('dispatch:full','dispatch:dacf','dispatch:relations','dispatch:fine','dispatch:original+verify')
    for p in sorted(Path(sys.argv[1]).glob('*.json')):
        q=json.loads(p.read_bytes())
        if q['status']!='complete':continue
        raw=q.get('profile',{}).get('memory',{})
        stages={k:[[{x:point.get(x) for x in fields} for point in visit] for visit in raw.get(k,())] for k in phases}
        print(json.dumps(dict(index=int(p.stem),stages=stages),allow_nan=False,separators=(',',':')))
