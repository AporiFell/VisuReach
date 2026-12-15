"""Explicit one-shot rc.5 lane. No implicit prefetch on Q4 per-candidate verification."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from cde_joint import adapt, build, observe, verify
from live_mcp import require, source_digest


def _query(q):
    require(type(q) is dict and set(q)=={"start","end","query","cursor","page_size","channel"}
            and q["channel"]=="subtitle" and type(q["query"]) is str and len(q["query"])<=512
            and type(q["cursor"]) is int and 0<=q["cursor"]<=10000
            and type(q["page_size"]) is int and 1<=q["page_size"]<=20
            and all(type(q[k]) in {int,float} for k in ("start","end"))
            and 0<=q["start"]<q["end"]<=86400, "not a subtitle-only query")
    return dict(q)


def _pictures(out, source, stream, addresses, delivery, proof):
    from PIL import Image
    journal, = (out/"cache/active-journal-v3").glob("*.jsonl")
    entries = [json.loads(l) for l in journal.read_text().splitlines() if l.strip()]
    rec, = (e for e in entries if e["event"]=="delivery_request")
    require(rec["video_sha256"]==proof["video_sha256"]==source and
            proof["source_integrity"]=="verified" and proof["semantic_support"]=="requires_independent_review",
            "source/claim mismatch")
    result = []
    for (ordinal,p), f, image, item in zip(addresses, rec["frames"], delivery[1:], proof["items"], strict=True):
        require(image["type"]=="image" and image["mimeType"]=="image/png" and
                f["evidence_id"]==item["evidence_id"] and f["evidence_id"] in delivery[0]["text"] and
                all((row["source_frame"],row["pts"],row["time_base"])==(ordinal,p,stream["time_base"])
                    for row in (f,item["frame"])) and item["integrity"]=="verified" and
                f["png_sha256"]==item["original_sha256"]==item["redecoded_sha256"], "proof mismatch")
        png = b64decode(image["data"], validate=True)
        native, = (path for path in (out/"cache").rglob(f"frame_{ordinal}.png") if path.parent.name=="native")
        require(source_digest(native)==f["png_sha256"] and sha256(png).hexdigest()==f["attachment_sha256"],
                "journal mismatch")
        with Image.open(BytesIO(png)) as img, Image.open(native) as origin:
            require(img.size==origin.size==(stream["width"],stream["height"]), "not source size")
            rgb = img.convert("RGB").tobytes()
            require(rgb==origin.convert("RGB").tobytes(), "altered original")
        result.append(dict(ordinal=ordinal,pts=p,time_base=stream["time_base"],stream=0,source=source,
                      sha256_rgb=sha256(rgb).hexdigest(),png=png,reference=f["evidence_id"],
                      semantic_support=proof["semantic_support"]))
    return result


def grouped(cp, addresses, time_base, queries, limits):
    """Return verified originals only to a trusted local operator; zero provider disclosure."""
    src, digest = cp.path, cp.grant["source"]
    require(cp.observer and cp.ew and cp.pl and not cp.replacements and cp.selected <= {"subtitle"},
            "batch needs an exclusive authorized rc.5 observer")
    require(1 <= len(addresses) <= min(8, limits.observations)
            and len(queries) <= limits.calls and (not queries or "subtitle" in cp.selected),
            "not enabled or budget exceeded")
    addresses = tuple((i,p) for i,p in addresses)
    require(all(type(i) is type(p) is int and i>=0 for i,p in addresses)
            and list(addresses)==sorted(set(addresses)), "invalid ordinal order")
    queries = tuple(_query(q) for q in queries)
    # Authorize the exact immutable set at admission, before/after every
    # MCP operation and before returning any private result. Never downgrade
    # a denied group to an implicitly authorized subset.
    probes = [dict(cp.grant, call_id=f"s{j}", algorithm="subtitle",
                   query=json.dumps(q,sort_keys=True), limit=q["page_size"], host=adapt.RC)
              for j,q in enumerate(queries,1)]
    probes.extend(dict(cp.grant,call_id=f"o{j}",algorithm="original",ordinal=i,pts=p,
                       stream=0,time_base=time_base,host=adapt.RC)
                  for j,(i,p) in enumerate(addresses,1))
    def check():
        require(cp._valid(cp.grant) and all(cp._valid(req) for req in probes)
                and source_digest(src)==digest and cp._valid(cp.grant), "source/grant changed")

    check()
    for path, pin in ((cp.ew,adapt.EW),(cp.pl,adapt.PL)):
        def git(*args):
            return subprocess.check_output(["git","-C",path,*args], text=True).strip()
        require(git("rev-parse","HEAD")==pin and not git("status","--porcelain"), "dependency mismatch")
    meta = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-protocol_whitelist","file","-select_streams","v","-show_entries",
        "stream=index,time_base,width,height:stream_side_data=rotation:frame=pts,width,height",
        "-of","json",src],timeout=300))
    stream, = meta["streams"]
    frames = meta["frames"]
    require(stream["index"]==0 and stream["time_base"]==time_base
            and not any(s.get("rotation",0) for s in stream.get("side_data_list",[]))
            and all((f["width"],f["height"])==(stream["width"],stream["height"]) for f in frames)
            and all(a["pts"]<b["pts"] for a,b in zip(frames,frames[1:]))
            and all(i<len(frames) and frames[i]["pts"]==p for i,p in addresses), "invalid exact address")
    with tempfile.TemporaryDirectory(prefix="q6-batch-") as tmp:
        wd = Path(tmp)
        plugin = build(wd, "B")
        out = wd/"batch"
        scratch = out/"scratch"
        scratch.mkdir(parents=True, mode=0o700)
        wrappers = observe.wrappers(out, True)
        cfg = out/"config.json"
        cfg.write_text(json.dumps(dict(evidenweftPath=str(cp.ew),prediloomPath=str(cp.pl),ic01=True,
                cacheDir=str(out/"cache"),compactEvidence=False,
                pythonPath=str(wrappers/"python"),ffmpegPath=str(wrappers/"ffmpeg"))))
        events = out/"events"
        env = dict(observe.env(),TMPDIR=str(scratch),PATH=str(wrappers)+":"+os.environ["PATH"],
                   CDE_EVENTS=str(events),CDE_LOG=str(out),CDE_COUNTS=str(out/"counts"),
                   CDE_EXTRACTOR=source_digest(plugin/"python/evidence.py"),CDE_ARM="B")
        transcript, texts = [], []
        with subprocess.Popen(["node",plugin/"mcp_stdio.js",cfg,cp.root],cwd=out,env=env,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            client = observe.Client(proc)
            def call(name, **kw):
                check()
                result = client.rpc("tools/call", name=name, arguments=kw)
                require(not result.get("isError"), "host refused "+name)
                check()
                if name=="video_text_search":
                    transcript.append((name,kw,result["content"]))
                return result["content"]
            try:
                client.rpc("initialize",protocolVersion="2025-11-25",capabilities={},
                           clientInfo={"name":"q6-batch","version":"1"})
                call("video_open",path=str(src))
                call("observation_goal",goal="Review requested originals and subtitle metadata independently")
                for q in queries:
                    block, = call("video_text_search", **q)
                    value = json.loads(block["text"])
                    require(value["source_sha256"]==digest and value["metadata_only"], "unbound subtitle")
                    texts.append(value)
                pictures = call("delivery_request",pts=[p for i,p in addresses], reason="Inspect exact original frames")
                ids = re.findall(r"evidence_id=(\S+)", pictures[0]["text"])
                require(len(set(ids))==len(ids)==len(addresses), "delivery incomplete")
                block, = call("claim_verify",evidence_ids=ids)
            finally:
                usage = observe.close(proc)
        (out/"raw.json").write_text(json.dumps(transcript))
        receipts = verify(out, "q6-rc5")
        originals = _pictures(out, digest, stream, addresses, pictures, json.loads(block["text"]))
        check()
        metrics = dict(**receipts,statistics=observe.cost(out),worker_cpu_s=usage.ru_utime+usage.ru_stime,
                     transport=[json.loads(l) for l in events.read_text().splitlines()] if events.exists() else [])
        cp.substats = metrics
        return dict(status="UNKNOWN", host=adapt.RC, source=digest, queries=texts, originals=originals,
                    discovery_calls=len(queries), observation_attempts=len(addresses), context_disclosures=0)
