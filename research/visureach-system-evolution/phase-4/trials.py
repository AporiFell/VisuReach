"""Paired policies for the same discrete marker questions, via the unchanged stdio interface."""
import argparse
import base64
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
import json
from pathlib import Path
import re
from statistics import median
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from PIL import Image

from lab import AUDIT, ROI, SCENES, SIZE, TREES, check, digest, fixture, session
from advisor import Need, View, advise, spread
from evidence_state import Evidence, Scope


@dataclass(frozen=True)
class Request:
    goal: str
    need: Need
    lo: int = 5000
    hi: int = 7000


FIND = Request("Find one source frame with the green document marker. A subtitle may help.",
               Need("exists", caption_hint=True))
FIRST = Request("Find the first frame showing the green marker. The caption is only a lead.",
                Need("first", caption_hint=True))
BOUNDED = Request("Look for a green marker only in [5250,6750) source ticks.",
                  Need("exists", caption_hint=True), 5250, 6750)
REQUESTS = (FIND, FIND, FIND, BOUNDED, FIRST, FIRST, FIND, FIRST)
ARMS = ("grid", "complete", "local", "no_index", "adaptive")


def read(client, clip, book, args):
    envelope, *blocks = client.call("delivery_request", **args)
    stamps = re.findall(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)", envelope["text"])
    check(clip.source[:16] in envelope["text"] and sorted(int(s[0]) for s in stamps) == sorted(args["pts"]),
          "wrong source or missing receipt")
    rows = []
    for (t, index, ref), block in zip(stamps, blocks, strict=True):
        # Mixed pool/direct batches may return in a different order than requested.
        index = int(index)
        check(clip.frames[index].pts == int(t) and block["mimeType"] == "image/png", "wrong clock")
        with Image.open(BytesIO(base64.b64decode(block["data"], validate=True))) as image:
            rgb = image.convert("RGB")
        check(rgb.size == SIZE and rgb.tobytes() == clip.pixels(index), "RGB vs independent decode")
        x, y, w, h = book.scope.roi
        colors = rgb.crop((x, y, x+w, y+h)).getcolors(1)
        marker = {(192, 32, 32): "draft", (32, 144, 64): "stored"}.get(
            colors[0][1] if colors else None, "unreadable")
        rows.append((int(t), ref, marker))
    proof = client.value("claim_verify", evidence_ids=[r[1] for r in rows])
    book.receive(book.scope, ROI, proof, rows)


def review(client, book, answer):
    if not answer.proof_pts:
        return
    ids = [book.visual[t][1] for t in answer.proof_pts]
    claims = [dict(content="Source-stamped document marker samples", evidence_ids=ids,
                   claim_scope="visual_region", kind="direct")]
    if answer.text_ref:
        claims.append(dict(content="Caption reports saving the document", evidence_ids=[answer.text_ref],
                           claim_scope="subtitle_text", kind="direct"))
    report = client.value("observation_review", final_claims=claims)
    check(len(report["final_claim_checks"]) == len(claims), "missing claim checks")
    for item in report["final_claim_checks"]:
        check(item["citation_state"] == "reference_present" and not item["scope_mismatches"]
              and not item["missing_or_invalid_refs"] and not item["same_source_groups"]
              and item["semantic_support"] == "requires_independent_review", "unsupported citation")


def plan_input(book, need, changes):
    answer = book.answer(need.kind, need.at)
    subtitle, ticks, _ = book.text.get("subtitle", ("not_checked", (), None))
    return View(book.scope.ticks, book.scope.time_base, book.unseen, answer.status, answer.reason,
                answer.witness, subtitle, ticks, book.text.get("asr", ("not_checked",))[0],
                changes, analysis_roi=tuple(i//2 for i in ROI))


def guided(client, clip, book, need, arm):
    changes = None
    trace = []
    while True:
        state = plan_input(book, need, changes)
        proposal = advise(need, state, client.tools, use_changes=arm != "no_index",
                          paused=arm == "local" and book.slots > 0 and state.status == "unknown")
        step = dict(decision=proposal.decision, why=proposal.why, unknown_before=len(state.unseen),
                    alternatives=[o.tool for o in proposal.alternatives])
        trace.append(step)
        action = proposal.choice
        if action is None:
            return trace
        name, args = action.tool, action.args
        step.update(tool=name, args=args)
        if name == "delivery_request":
            read(client, clip, book, args)
        elif name == "video_text_search":
            result = client.value(name, **args)
            channel = args["channel"]
            book.track(book.scope, channel, result)
            if channel == "subtitle":
                for item in result.get("items", []):
                    check((item["start_seconds"], item["end_seconds"]) == (clip.cue.start, clip.cue.end)
                          and result["stream"]["index"] == clip.cue.stream, "subtitle vs packet")
            step.update(track=book.text[channel][0], cue=book.text[channel][1])
        elif name in ("change_search", "evidence_search"):
            guide = client.value("observer_guide", tool=name)
            check(guide["tool"] == name and guide["boundary"] and guide["when"], "guide unavailable")
            result = client.value(name, **args)
            check(result["metadata_only"] and result["result_ref"], "nomination metadata")
            if name == "evidence_search":
                coord = result["coordinates"]
                check((coord["analysis_width"], coord["analysis_height"]) == (320, 160), "ROI mapping")
            rows = result["items"]
            for row in rows:
                check(row["frame_id"].startswith(clip.source + ":") and row["time_base"] == book.scope.time_base
                      and row["pts"] in book.scope.ticks, "wrong proposal scope")
            changes = tuple(dict.fromkeys(r["pts"] for r in rows))
            step.update(lead_pts=changes, total=result["total"], more=result["next_cursor"] is not None)
        else:
            raise ValueError("unknown proposal")
        check(state != plan_input(book, need, changes), "no progress, do not repeat a completed request")


def trial(root, clip, task, arm):
    check(arm in ARMS, "policy")
    need = task.need
    scope = Scope(clip.source, uuid4().hex, uuid4().hex, 1, clip.frames[0].time_base,
                  tuple(s.pts for s in clip.frames), task.lo, task.hi, ROI)
    book = Evidence(scope)
    with session(root, clip.path.parent) as client:
        check(client.version == "0.6.0" and len(client.tools) == 32, "baseline registry")
        client.call("video_open", path=str(clip.path))
        client.call("observation_goal", goal=task.goal)
        setup = sum(c["ms"] for c in client.calls)
        start = time.perf_counter()
        if arm in ("complete", "grid"):
            check(need.kind in ("exists", "first"), "fixed visual controls only")
            pts = scope.ticks if arm == "complete" else spread(scope.ticks)
            trace = []
            for i in range(0, len(pts), 4):
                args = dict(pts=list(pts[i:i+4]), reason="Read selected document marker samples")
                read(client, clip, book, args)
                trace.append(dict(tool="delivery_request", args=args))
        else:
            trace = guided(client, clip, book, need, arm)
        answer = book.answer(need.kind, need.at)
        review(client, book, answer)
        elapsed = time.perf_counter() - start
        calls = client.calls[2:]
        check(len(book.visual) == book.slots == sum(c["images"] for c in calls), "duplicate or missing original")
        costs = dict(setup_ms=round(setup, 2), steps_ms=round(1000*elapsed, 2),
                     tool_ms=round(sum(c["ms"] for c in calls), 2), calls=len(calls),
                     images=book.slots, text_bytes=sum(c["text_bytes"] for c in calls),
                     base64_bytes=sum(c["base64_bytes"] for c in calls))
        # Bind proof and coverage independently of per-session IDs and delivery order.
        def signature(pts):
            return digest(json.dumps([scope.source, scope.time_base, scope.roi,
                                      [(t, book.visual[t][0], book.visual[t][2]) for t in pts]]).encode())

        return dict(policy=arm, proof_signature=signature(answer.proof_pts),
                    visual_signature=signature(sorted(book.visual)), status=answer.status, reason=answer.reason, witness=answer.witness,
                    proof=answer.proof_pts, reviewed=bool(answer.proof_pts),
                    read_pts=sorted(book.visual), unseen_runs=book.gaps(), unreadable=book.unreadable,
                    channels={k: v[0] for k, v in book.text.items()}, trace=trace,
                    tools=dict(Counter(c["name"] for c in calls)), cost=costs, registry=client.catalog_hash)


def run(repeats, detail=False):
    check(repeats >= 1, "positive repeats")
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        clips = [fixture(root/s.name, s) for s in SCENES]
        print(json.dumps(dict(audit=AUDIT, plugin=TREES[AUDIT],
                              sources={s.name: c.source for s, c in zip(SCENES, clips, strict=True)})))
        results = {}
        for r in range(repeats):
            for i, (scene, clip, task) in enumerate(zip(SCENES, clips, REQUESTS, strict=True)):
                order = (i+r) % len(ARMS)
                for arm in ARMS[order:] + ARMS[:order]:
                    row = trial(root/f"run-{r}-{i}-{arm}", clip, task, arm)
                    rows = results.setdefault((scene.name, arm), [])
                    if rows:
                        check(all(row[k] == rows[0][k] for k in row if k != "cost"), "semantic drift")
                    rows.append(row)
                    if detail or r == 0:
                        out = row if detail else {k: row[k] for k in (
                            "status", "reason", "witness", "proof", "unseen_runs", "unreadable", "cost")}
                        print(json.dumps(dict(scene=scene.name, repeat=r, arm=arm, result=out)), flush=True)
        for arm in ARMS:
            rows = [results[s.name, arm] for s in SCENES]
            totals = {k: [round(sum(rs[r]["cost"][k] for rs in rows), 2) for r in range(repeats)]
                      for k in rows[0][0]["cost"]}
            equal = conclusions = coverage = 0
            for scene, rs in zip(SCENES, rows, strict=True):
                ref, actual = results[scene.name, "complete"][0], rs[0]
                same = all(actual[k] == ref[k] for k in ("status", "reason"))
                if ref["status"] == "first":
                    same = same and ref["witness"] == actual["witness"]
                conclusions += same
                equal += same and actual["proof_signature"] == ref["proof_signature"]
                coverage += actual["visual_signature"] == ref["visual_signature"]
            print(json.dumps(dict(summary=arm, repeats=repeats, same_conclusion=conclusions,
                                  same_answer_and_proof=equal, same_visual_set=coverage, totals=totals,
                                  medians={k: median(v) for k, v in totals.items()})))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--detail", action="store_true")
    args = parser.parse_args()
    run(args.repeats, args.detail)
