"""Aggregate immutable receipts without claiming paired significance."""
import argparse
from collections import defaultdict
from pathlib import Path
import json
from statistics import median

def one(file):
    rows=[json.loads(l) for l in file.read_text().splitlines()]
    assert all(r["exact"] and r["live_agent"]=="BLOCKED" and r["time_to_answer"] is None for r in rows)
    grouped=defaultdict(list)
    for r in rows:grouped[r["lane"]].append(r)
    assert len({(r["case"],tuple(tuple(x["q"]) for x in r["rows"])) for r in rows})==1
    for k,items in grouped.items():
        med=lambda f:round(median(f(r) for r in items),4)
        pub={"job":file.stem,"lane":k,"runs":len(items),"wall":med(lambda r:r["sampled"]["wall"]),
             "cpu":med(lambda r:r["total"]["cpu"]),"rss":med(lambda r:r["sampled"]["rss"]/2**20),
             "pss":med(lambda r:r["sampled"]["pss"]/2**20),
             "rchar":med(lambda r:r["total"]["rchar"]/2**20),"wchar":med(lambda r:r["total"]["wchar"]/2**20),
             "read":med(lambda r:r["total"]["read_bytes"]/2**20),
             "write":med(lambda r:r["total"]["write_bytes"]/2**20),
             "decoded":med(lambda r:r["total"]["decoded_confirmed"]),
             "emitted":med(lambda r:r["total"]["emitted_confirmed"]),
             "missing_ffmpeg_logs":sum(r["total"]["decoder_log_missing"] for r in items),
             "candidate":med(lambda r:r["candidate"]["t_s"]),
             "w_first":med(lambda r:r["rows"][0]["t_s"]),
             "w_nonempty":med(lambda r:next((x["t_s"] for x in r["rows"] if x.get("findings",x["n"])),0))
                         if any(x.get("findings",x["n"]) for x in items[0]["rows"]) else None,
             "w_evidence":med(lambda r:r["evidence"]["t_s"]) if items[0]["evidence"] else None,
             "cumulative":{i:med(lambda r:r["rows"][i-1]["t_s"]) for i in (1,2,3,5,10)
                           if i<=len(items[0]["rows"])},
             "first_phase_ns":{n:med(lambda r:r["rows"][0]["actual"]["phase_ns"][n]) for n in
                               items[0]["rows"][0]["actual"].get("phase_ns",{})},
             "new":med(lambda r:sum(x["actual"].get("new",0) for x in r["rows"])),
             "reuse":med(lambda r:sum(x["actual"].get("reused",0) for x in r["rows"])),
             "imported":med(lambda r:(r["handoff"] or {}).get("imported",0)),
             "window_extras":med(lambda r:(r["handoff"] or {}).get("outside_request_roots",0)),
             "visual":items[0]["rows"][-1]["actual"].get("visual"),
             "activations":[i+1 for i,x in enumerate(items[0]["rows"])
                            if x["actual"].get("reason",{}).get("action")=="complete_window"]}
        yield pub

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs",nargs="+",type=Path)
    for path in p.parse_args().inputs:
        for row in one(path):print(json.dumps(row,separators=(",",":")))
