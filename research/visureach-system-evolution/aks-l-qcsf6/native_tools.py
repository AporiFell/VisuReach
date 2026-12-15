"""Explicit, local observation commands. Never treat native pixel work as metadata."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import math
import re

from live_mcp import require


def _prepare(row):
    # Fixed schemas; no paths, arbitrary tool names, session IDs or raw
    # prior-result handles on input. The host identifies earlier triggers.
    q = dict(row)
    op = q.pop("kind")
    allowed = {
        "routes": {"start","end","page_size"},
        "figure": {"pts"},
        "appearance": {"pts","start","end","page_size"},
        "compare": {"pts_a","pts_b"},
        "triggers": {"start","end","page_size"},
        "recheck": {"start","end","page_size","trigger_step","item","fps"},
        "resample": {"start","end","count"},
        "semantic": {"query","start","end","page_size"},
    }
    require(q.keys() <= allowed[op], "unsupported native arguments")
    if "start" in q or "end" in q or op in ("resample","recheck"):
        require(all(type(q[t]) in (int,float) and math.isfinite(q[t]) for t in ("start","end"))
                and q["start"] < q["end"], "invalid interval")
    if "page_size" in allowed[op]:
        k = q.setdefault("page_size", 4)
        require(type(k) is int and 1<=k<=8, "invalid page")
    if "pts" in allowed[op]:
        require(type(q["pts"]) is int, "integer PTS required")
    if op=="semantic":
        require(type(q["query"]) is str and 0<len(q["query"])<=512, "invalid query")
    if op=="compare":
        require(type(q["pts_a"]) is type(q["pts_b"]) is int and q["pts_a"]!=q["pts_b"],
                "two distinct PTS required")
    if op=="recheck":
        require(type(q["fps"]) in (int,float) and math.isfinite(q["fps"]) and q["fps"]>0
                and all(type(q[k]) is int and q[k]>=0 for k in ("trigger_step","item")), "invalid trigger")
    if op=="resample":
        require(type(q["count"]) is int and 1<=q["count"]<=8, "invalid image count")
    originals = {"figure":1,"appearance":1,"compare":2,
                 "recheck":q.get("page_size",0),"resample":q.get("count",0)}.get(op,0)
    return op,q,originals


def _resample(mcp, q, check):
    from PIL import Image
    receipt,*images = mcp._tool("source_resample", **q, reason="Inspect the exact unobserved interval")
    points = re.findall(r"pts=(-?\d+) source_frame=(\d+) .*?evidence_id=(\S+)",receipt["text"])
    require(len(points)==len(images)<=q["count"], "missing native receipt")
    if not points:
        return dict(status="NOT_FOUND", originals=[])
    check()
    block, = mcp._tool("claim_verify", evidence_ids=[ref for _,_,ref in points])
    proof = json.loads(block["text"])
    require(proof["video_sha256"]==mcp.sha and proof["source_integrity"]=="verified"
            and proof["semantic_support"]=="requires_independent_review", "unverified source")
    folder = Path(mcp._folder.name)/"cache"
    journal, = (folder/"active-journal-v3").glob("*.jsonl")
    rows = [json.loads(l) for l in journal.read_text().splitlines() if l.strip()]
    latest = next(row for row in reversed(rows) if row["event"]=="source_resample")
    require(latest["video_sha256"]==mcp.sha, "invalid sample journal")
    mapping = {r["evidence_id"]:r for r in latest["frames"]}
    originals = []
    for (p,i,ref),img,item in zip(points,images,proof["items"],strict=True):
        frame = item["frame"]
        require(item["evidence_id"]==ref and item["integrity"]=="verified"
                and (frame["pts"],frame["source_frame"],frame["time_base"])==(int(p),int(i),mcp.time_base)
                and img["type"]=="image" and img["mimeType"]=="image/png", "address mismatch")
        png = b64decode(img["data"], validate=True)
        # Transport may recompress the PNG. Verify both independent hashes
        # and full decoded pixels, rather than equating the two containers.
        native, = (path for path in folder.rglob(f"frame_{i}.png") if path.parent.name=="native")
        entry = mapping[ref]
        require(sha256(png).hexdigest()==entry["attachment_sha256"] and
                sha256(native.read_bytes()).hexdigest()==entry["png_sha256"]==item["original_sha256"]
                ==item["redecoded_sha256"], "PNG mismatch")
        with Image.open(BytesIO(png)) as picture, Image.open(native) as original:
            require(picture.size==original.size==mcp.shape, "not original size")
            rgb = picture.convert("RGB").tobytes()
            require(rgb==original.convert("RGB").tobytes(), "pixel mismatch")
        originals.append(dict(pts=int(p),ordinal=int(i),time_base=mcp.time_base,stream=0,source=mcp.sha,
                              reference=ref,semantic_support=proof["semantic_support"],
                              sha256_rgb=sha256(rgb).hexdigest(),png=png))
    return dict(status="OBSERVED",originals=originals)


def native(cp, commands, limits):
    """Operator-only, exact full-file grant, reserve all work before any observation."""
    require(cp.selected=={"navigation"} and not cp.replacements and cp.observer,
            "dedicated native route required")
    steps = [_prepare(r) for r in commands]
    count = sum(n for op,q,n in steps)
    require(0<len(steps)<=limits.calls and count<=limits.observations and
            sum(q.get("page_size",1) for op,q,n in steps)<=limits.candidates and
            limits.samples is limits.features is None, "cannot admit native budget")
    requests = [dict(cp.grant,algorithm="navigation",call_id=f"n{j}",operation=op,
                     query=json.dumps(q,sort_keys=True),limit=q.get("page_size",1),
                     original_reservation=n) for j,(op,q,n) in enumerate(steps)]
    mcp = cp.live
    def check():
        require(cp._valid(cp.grant) and all(cp._valid(r) for r in requests), "authorization withdrawn")
        mcp._validate(cp.grant)
    results = []
    with mcp._lock:
        check()
        mcp._open(cp.grant)
        for op,q,n in steps:
            check()
            if op=="resample":
                data = _resample(mcp,q,check)
            else:
                if op=="recheck":
                    idx = q.pop("trigger_step")
                    require(idx<len(results) and results[idx]["kind"]=="triggers", "missing trigger parent")
                    parent = results[idx]["result"]
                    trigger = parent["items"][q.pop("item")]
                    block, = mcp._tool("change_recheck",trigger_result_ref=parent["result_ref"],
                                       trigger_id=trigger["trigger_id"],**q)
                elif op=="triggers":
                    block, = mcp._tool("change_triggers",**q)
                elif op=="figure":
                    block, = mcp._tool("relation_figure2",**q)
                elif op=="appearance":
                    block, = mcp._tool("appearance_search",**q)
                elif op=="compare":
                    block, = mcp._tool("visual_compare",**q)
                elif op=="routes":
                    block, = mcp._tool("evidence_routes",channel="catalogue",**q)
                elif op=="semantic":
                    block, = mcp._tool("semantic_search",**q)
                else:
                    raise ValueError("unsupported operation")
                data = json.loads(block["text"])
            check()
            results.append(dict(kind=op,result=data))
    return dict(source=cp.grant["source"],status="UNKNOWN",steps=results,observation_reservation=count,
                originals=sum(len(r["result"].get("originals",[])) for r in results if r["kind"]=="resample"),
                discovery_calls=len(steps),context_disclosures=0)
