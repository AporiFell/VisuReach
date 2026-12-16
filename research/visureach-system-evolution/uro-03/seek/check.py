"""Recount pinned request records without video files. No new validation of media."""
from pathlib import Path
import json
import sys


CASES={
 "short.json": (2726, ["full","lazy","shared","key","key","shared","lazy","full"],8),
 "final-contract.json": (2726, ["lazy","shared","key"],8),
 "short-promote.json": (2726, ["lazy","shared","full"],3),
 "short-fault.json": (2726, ["lazy","key","tiny"],1),
 "long.json": (76185, ["key","lazy"],8),
 "long-mismatch.json": (76185, ["normal","mismatch"],1),
}
PINS={2726:"615749322254b066f3f9009bef2790313fb7f579e4eb643edef09671c9fa35dd",
      76185:"0d316d8cde6beeabb7a118036221f3a98855765a46e2660c1127218048c51073"}


def split(row):
    """Account for direct native, fallback and independent verification decoders."""
    m=row["mcp"]
    events=m["starts"]
    records=m["decoded"]
    hit=events.count("png_hit")
    failed=events.count("seek_attempt")-events.count("seek_accepted")
    # These fixed controls either have a single failed seek at the first slot
    # or a final duplicate after promotion. No attempt to infer arbitrary traces.
    assert failed==int(row["case"]=="fault" or row["arm"]=="mismatch")
    assert hit==int(row["case"]=="promote" and row["arm"] in ("full","shared"))
    assert len(records)==events.count("decode")==2*len(row["images"])-hit+failed
    assert all(x["errors"]==0 and x["decoded"]>0 for x in records)
    assert sum(x["encoded"] for x in records)==len(records)-int(row["case"]=="fault")
    first=list(records[:failed])
    left=records[failed:]
    pre=left[:-1] if hit else left
    deliveries=first+pre[::2]
    proofs=pre[1::2]+(left[-1:] if hit else [])
    assert all(item["seconds"] is None and item["decoded"]>frame["source_frame"] and
               item["encoded"]==1 for item,frame in zip(proofs,row["images"],strict=True))
    return dict(delivery=sum(x["decoded"] for x in deliveries),
                proof=sum(x["decoded"] for x in proofs),pngs=sum(x["encoded"] for x in records),
                clock_frames=row["clock"]["frames"]*(1+events.count("clock")),
                index_starts=m["index_starts"],hits=hit)


def check(name):
    n,arms,count=CASES[name]
    d=json.loads(Path(__file__).with_name(name).read_text())
    rows=d["rows"]
    assert d["external_rgb_verified"] is True and [r["arm"] for r in rows]==arms
    assert len(set(r["result_sha"] for r in rows))==1
    assert len(set(r["clock"]["raw_sha"] for r in rows))==1
    assert len(set(json.dumps([{k:v for k,v in x.items() if k!="in_catalog"} for x in r["images"]],
                             sort_keys=True) for r in rows))==1
    assert d["stream"]["index"]==0
    indices=d["ids"]+d["ids"][:int(name=="short-promote.json")]
    for row in rows:
        arm=row["arm"]
        m=row["mcp"]
        assert row["source"]==PINS[n] and row["clock"]["frames"]==n
        assert m["originals"]==len(row["images"])==count
        assert [x["source_frame"] for x in row["images"]]==indices
        assert all(x["time_base"]==d["stream"]["time_base"] for x in row["images"])
        imported=int(arm in ("shared","key","normal","mismatch"))
        assert m["starts"].count("imported_clock")==imported==row["lease"].get("hits",0)
        assert row["lease"].get("releases",0)==imported
        assert m["index_starts"]==int(arm=="full" or row["case"]=="promote")
        if m["index_starts"]:
            assert row["index"]["source_frames"]==n and row["index"]["sampling"]["fps"]==5
        if name=="final-contract.json":
            raw=json.loads(Path(__file__).with_name("short.json").read_text())
            assert row["result_sha"]==raw["rows"][0]["result_sha"]
            if imported:
                assert 0<row["lease"]["peak_metadata_charge"]<=64<<20
        if name=="long-mismatch.json":
            info,=[json.loads(s.partition(":")[2]) for s in m["starts"] if s.startswith("compare:")]
            assert info["base"]==d["stream"]["time_base"] and len(info["received"])==1
            assert info["pts"]==[row["images"][0]["pts"]]
            assert (info["pts"]!=info["received"])==(arm=="mismatch")
        print(name,arm,row["wall_s"],row["cpu_s"],row["peak_sampled_rss_mib"],split(row))
    return len(rows),count*len(rows)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("run with assertions enabled")
    r=[check(n) for n in (sys.argv[1:] or CASES)]
    print("requests",sum(x for x,y in r),"verified slots", sum(y for x,y in r))
