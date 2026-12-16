"""Emit resource-attribution tables from complete #298 JSON samples."""
from collections import defaultdict
from pathlib import Path
import json
import sys

KEYS=("wall","self_user","self_sys","children_user","children_sys")
def lines(p):
    d=json.loads(Path(p).read_bytes())
    profile=d.get("profile") or {}
    print("status:",d["status"],"--",d.get("stage"))
    print("|计时段（嵌套行不可相加）|调用数|墙钟 s|本进程 user s|本进程 sys s|已回收子树 user+sys s|")
    print("|---|---:|---:|---:|---:|---:|")
    for label,k in profile.get("timers",{}).items():
        print(f'|{label}|{k["count"]:,}|{k["wall"]:.3f}|{k["self_user"]:.3f}|{k["self_sys"]:.3f}|{k["children_user"]+k["children_sys"]:.3f}|')
    print("\nPeak trees; each metric uses its own sampling timestamp")
    for mode,row in d["peaks"].items():
        print(mode,round(row[mode]/2**20,2),
              [(proc["name"],round((proc[mode] or 0)/2**20,2)) for proc in row["procs"]])
    print("\nMeasured API-exclusive-of-nested-wrappers, current thread CPU; not all native work")
    sums=defaultdict(lambda:[0,0])
    for key,(n,ns) in profile.get("native_calls",{}).items():
        cut=key.rfind(":"); label=key[:cut]+":"+key[cut+1:].split(".")[0]
        sums[label][0]+=n;sums[label][1]+=ns
    for label,(n,ns) in sorted(sums.items()):print(label,n,round(ns/1e9,3))
    print("\nByte receipts:", profile.get("files"))
    print("\nDirect child categories wait4:",profile.get("waited"))
    print("\nBound, hashed database and byte counts:",d.get("request",{}).get("lifecycle"))
if __name__=="__main__":
    for p in sys.argv[1:]:lines(p)
