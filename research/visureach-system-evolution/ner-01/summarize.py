"""Check reverse-pair workload and complete output hashes; print measured medians."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

ARMS=("stock","dict","sql_mem","sql_file","native")
SIZES=((0,1),(32,6),(128,8))
HERE=Path(__file__).resolve().parent


def table(path):
    packet=json.loads(path.read_bytes())
    rows=packet["rows"]
    for name,d in packet["host"]["sources"].items():
        if name not in ("bench.py","backends.py","batch.cc") or hashlib.sha256(
           (HERE/name).read_bytes()).hexdigest()!=d:
            raise ValueError("incompatible source")
    assert len(rows)==30
    print("|记录数|路径|子图墙钟 ms|CPU ms|完整子进程 ms|高水 RSS KiB|完成 PSS KiB|逻辑读/写 B|内核写 B|")
    print("|--:|:--|--:|--:|--:|--:|--:|--:|--:|")
    for size in SIZES:
        view=[r for r in rows if (r["steps"],r["width"])==size]
        assert tuple(x["arm"] for x in view)==ARMS+ARMS[::-1]
        assert len({r["workload"] for r in view})==len({r["output"] for r in view})==1
        for arm in ARMS:
            runs=[r for r in view if r["arm"]==arm]
            def stat(f):
                return median(f(r) for r in runs)
            def ms(j):
                return stat(lambda r:sum(x[j] for x in r["phases"].values()))/1e6
            print(f"|{view[0]['rows']}|{arm}|{ms(0):.3f}|{ms(1):.3f}|"
                  f"{stat(lambda r:r['whole_subprocess_wall_ns'])/1e6:.3f}|"
                  f"{stat(lambda r:r['mem_after']['rss_hwm_kib']):.0f}|"
                  f"{stat(lambda r:r['mem_after']['Pss_kib']):.0f}|"
                  f"{stat(lambda r:r['io']['rchar']):.0f} / {stat(lambda r:r['io']['wchar']):.0f}|"
                  f"{stat(lambda r:r['io']['write_bytes']):.0f}|")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("path",type=Path)
    args=p.parse_args()
    if not __debug__:
        raise ValueError("assertions required")
    table(args.path)
