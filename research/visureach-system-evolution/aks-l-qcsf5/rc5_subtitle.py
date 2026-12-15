"""Optional Q5 adapter for the earlier version-pinned subtitle export research.

Not installed/default. Accepts a trusted task grant and exact source pin only.
No ASR, downloads, credentials, or arbitrary MCP action from the decision provider.
"""
from argparse import ArgumentParser
from contextlib import contextmanager, redirect_stdout
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from cde_joint import build, adapt, media, observe, verify
from host import Limits, Runtime, trace
from live_mcp import LiveMCP, source_digest


def require(ok, why):
    if not ok:
        raise ValueError(why)


@contextmanager
def subtitle(allowed_root, source, grant, ew, pl):
    """Return (callable, telemetry); instance lifetime is a single granted task."""
    root, src = allowed_root.resolve(strict=True), source.resolve(strict=True)
    source_hash = grant["source"]
    require(src.is_relative_to(root) and src.is_file() and source_digest(src)==source_hash,
            "unbound subtitle source")
    for path,commit in ((ew,adapt.EW),(pl,adapt.PL)):
        pin = subprocess.check_output(["git","-C",path,"rev-parse","HEAD"],text=True).strip()
        dirty = subprocess.check_output(["git","-C",path,"status","--porcelain"],text=True).strip()
        require(pin==commit and not dirty,"unpinned research dependency")
    with tempfile.TemporaryDirectory(prefix="q5-rc5-") as tmp:
        wd=Path(tmp)
        b=build(wd,"B")
        out=wd/"work"
        out.mkdir(mode=0o700)
        scratch=out/"scratch"
        scratch.mkdir(mode=0o700)
        wrappers=observe.wrappers(out,False)
        cfg=out/"config.json"
        cfg.write_text(json.dumps(dict(evidenweftPath=str(ew),prediloomPath=str(pl),ic01=True,
                cacheDir=str(out/"cache"), compactEvidence=False,
                pythonPath=str(wrappers/"python"),ffmpegPath=str(wrappers/"ffmpeg"))))
        events=out/"events"
        env=dict(observe.env(),TMPDIR=str(scratch),PATH=str(wrappers)+":"+os.environ["PATH"],
                 CDE_EVENTS=str(events),CDE_LOG=str(out),CDE_COUNTS=str(out/"counts"),
                 CDE_EXTRACTOR=source_digest(b/"python/evidence.py"),CDE_ARM="B")
        calls=[]
        result={}
        opened=False
        with subprocess.Popen(["node",b/"mcp_stdio.js",cfg,root],cwd=out,env=env,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            client=observe.Client(proc)
            def tool(name, params):
                msg=client.rpc("tools/call",name=name,arguments=params)
                require(not msg.get("isError"),"rc.5 tool refused "+name)
                calls.append((name,params,msg["content"]))
                return msg["content"]
            def run(req):
                nonlocal opened
                require(all(req.get(k)==v for k,v in grant.items()) and
                        src.resolve(strict=True)==src and source_digest(src)==source_hash,
                        "subtitle task source changed")
                q=json.loads(req["query"])
                require(type(q) is dict and set(q)=={"start","end","query","cursor","page_size","channel"}
                        and q["channel"]=="subtitle" and type(q["query"]) is str and
                        len(q["query"])<=512 and type(q["cursor"]) is int and 0<=q["cursor"]<=10000
                        and type(q["page_size"]) is int and 1<=q["page_size"]<=20
                        and all(type(q[k]) in {int,float} for k in ("start","end"))
                        and 0<=q["start"]<q["end"]<=86400,"invalid subtitle-only query")
                if not opened:
                    client.rpc("initialize",protocolVersion="2025-11-25",capabilities={},
                               clientInfo={"name":"q5-rc5-subtitle-research","version":"1"})
                    tool("video_open",{"path":str(src)})
                    tool("observation_goal",{"goal":"Check existing subtitle metadata, not visual truth"})
                    opened=True
                block,=tool("video_text_search",q)
                val=json.loads(block["text"])
                require(val["source_sha256"]==source_hash and val["metadata_only"]
                        and source_digest(src)==source_hash,"subtitle source changed or missing receipt")
                return dict(status="UNKNOWN",candidates=[],subtitle=val)
            try:
                yield run,result
            finally:
                usage=observe.close(proc)
                if opened:
                    (out/"raw.json").write_text(json.dumps(calls))
                    data=verify(out,"q5-root")
                    result.update(data,statistics=observe.cost(out),worker_cpu_s=usage.ru_utime+usage.ru_stime)
                    require(proc.returncode==0,"rc.5 worker did not close cleanly")


def demo(ew,pl):
    with tempfile.TemporaryDirectory(prefix="q5-subtitle-source-") as tmp:
        folder=Path(tmp)/"fixture"
        with redirect_stdout(sys.stderr):
            media.create(folder)
        root=folder/"media"
        src=root/"text.mkv"
        task=dict(task_id="q5-rc5-demo",source=source_digest(src),scope="pinned-synthetic-entire-stream-0")
        guard=lambda req: all(req.get(k)==v for k,v in task.items()) and source_digest(src)==task["source"]
        with subtitle(root,src,task,ew,pl) as (text,metrics), LiveMCP(src,task["source"],root) as live:
            q=[dict(calls=[dict(algorithm="subtitle",query=json.dumps(a),limit=1,
                                gap="Existing text timing",expect="Metadata only")])
                for a in observe.queries(8)]
            q += [dict(calls=[dict(algorithm="overview",query="overview",limit=2,
                                   gap="Native visual support",expect="Exact proposal address")])]
            # Inspect an agreed address by reading the real provider view; the address
            # is not assumed at dispatch and no archived candidate is used.
            fixed=iter(q)
            def provider(v):
                step=next(fixed,None)
                if step is not None:
                    return step
                row=v["history"][-1]
                if row["observed"]:
                    return dict(stop="UNKNOWN",reason="Pixels and subtitle receipts do not establish the claim")
                return dict(inspect=[dict(call_id=row["call_id"],id=row["eligible"][0])],
                            gap="Need one actual original",expect="Independent source proof")
            report=Runtime(dict(task,question="Check existing subtitle and one original"),
                           {"subtitle":text,"overview":live.overview}, authorize=guard,verify=live.verify,
                           limits=Limits(calls=12,candidates=20,observations=1)).run(provider,mode="fixed-compatibility-trace")
            o=live.stats()
            require(report["status"]=="UNKNOWN" and report["budgets"]["observation"]["attempts"]==1
                    and o["originals"]==1 and report["metrics"]["calls"]==9,
                    "unverified mixed integration")
        require(metrics["statistics"]["extract"]==1 and metrics["track_refs"]==8,
                "subtitle reuse or track receipt mismatch")
        return dict(status=report["status"],budgets=report["budgets"],rc5=adapt.RC,
                    subtitle=metrics,original_host=o,
                    limitation="two version-pinned MCP processes; no cross-host clocks or decoder cache")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("evidenweft",type=Path)
    p.add_argument("prediloom",type=Path)
    args=p.parse_args()
    print(json.dumps(demo(args.evidenweft.resolve(),args.prediloom.resolve()),indent=2))
