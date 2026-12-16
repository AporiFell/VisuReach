"""Live seek emits one frame with the WRONG PTS; validation must reject and re-decode."""
from pathlib import Path
import argparse
import json
import bench


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--worker",nargs=5)
    p.add_argument("--video",type=Path)
    p.add_argument("--sha")
    p.add_argument("--ordinal",type=int,default=1000)
    p.add_argument("--out",type=Path,default=Path("long-mismatch.json"))
    a=p.parse_args()
    if a.worker:
        src,arm,case,ids,pin=a.worker
        import route
        stage=route.stage
        def instrument(folder,lazy):
            plugin=stage(folder,lazy)
            index=plugin/"index.js"
            code=index.read_text()
            f="const select = pts.map("
            assert code.count(f)==1
            if arm=="mismatch":
                # Only the test filter input changes. Keep requested PTS,
                # clock, telemetry, comparison, fallback and proof unchanged.
                code=code.replace(f,"const select = indices.map(i=>timeline[i+1].pts).map(")
            marker="if (base !== binding.manifest.time_base"
            assert code.count(marker)==1
            code=code.replace(marker,"""appendFileSync(join(HERE,'spawns'),
                'compare:'+JSON.stringify({pts,received,base})+'\\n')
    """+marker)
            index.write_text(code)
            return plugin
        route.stage=instrument
        r=bench.run_worker(Path(src),"key",case,json.loads(ids),pin,rejected_png=int(arm=="mismatch"))
        r["arm"]=arm
        e=r["mcp"]["starts"]
        compare,=[json.loads(x.partition(":")[2]) for x in e if x.startswith("compare:")]
        assert compare["base"]==r["images"][0]["time_base"]
        assert compare["pts"]==[r["images"][0]["pts"]]
        assert len(compare["received"])==1
        assert (compare["pts"]!=compare["received"])==(arm=="mismatch")
        assert e.count("seek_attempt")==1 and e.count("seek_accepted")==int(arm=="normal")
        assert e.count("decode")==2+int(arm=="mismatch")
        print(json.dumps(r))
        return
    src=a.video.resolve(strict=True)
    rows=[]
    for arm in ("normal","mismatch"):
        row=bench.run(src,arm,"direct",[a.ordinal],a.sha,entry=__file__)
        print(arm,row["wall_s"],row["mcp"]["starts"], flush=True)
        rows.append(row)
    assert rows[0]["result_sha"]==rows[1]["result_sha"]
    stream=bench.oracle(src,[a.ordinal],rows)
    a.out.write_text(json.dumps(dict(rows=rows,ids=[a.ordinal],stream=stream,
                                      external_rgb_verified=True),indent=2)+"\n")


if __name__=="__main__":
    main()
