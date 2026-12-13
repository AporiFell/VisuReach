"""Research-only, source-bound evidence. No changes to production claims or measurements."""
from dataclasses import asdict
from fractions import Fraction as F
import json

from fixtures import check, digest

SCOPES = {"visual": "visual_region", "ocr": "ocr_text",
          "subtitle": "subtitle_text", "asr": "transcribed_audio"}


def window(start, end, guard=0):
    lo, hi, margin = map(F, (start, end, guard))
    check(lo < hi and margin >= 0, "invalid half-open interval")
    return dict(start=str(lo), end=str(hi), guard=str(margin))


def mapped(anchor, start, stop, tick, guard):
    check(type(start) is int and type(stop) is int and F(tick) > 0, "invalid ticks")
    return window(anchor.start + start * F(tick), anchor.start + stop * F(tick), guard)


def overlap(a, b):
    left = max(F(a["start"]), F(b["start"]))
    right = min(F(a["end"]), F(b["end"]))
    if left < right:
        return "nominal"
    if left - right < F(a["guard"]) + F(b["guard"]):
        return "possible"
    return "disjoint"


def outcome(response):
    """Keep a failed attempt, an absent track, and two kinds of empty response distinct."""
    status = response["status"]
    if status != "completed":
        return {"unavailable": "unavailable", "dependency_missing": "dependency_missing",
                "unsupported": "unsupported", "not_run": "not_run"}.get(status, "failed")
    items = response.get("items")
    if not isinstance(items, list):
        return "failed"
    if items:
        return "hit"
    if response.get("cursor", 0) or response.get("total", 0):
        return "page_empty"
    return "no_match" if response.get("unfiltered_items") else "checked_empty"


def observation(source, channel, method, anchor, span, raw, payload, quality, history,
                *, ref=None, parent=None):
    """A parent expresses derivation. A search hint is never an evidence parent."""
    check(bool(history) and bool(quality), "missing provenance")
    if channel == "ocr":
        check(parent and parent["channel"] == "visual" and parent["asset"] == source
              and parent["anchor"] == asdict(anchor) and parent["span"] == span
              and parent["payload"]["png_sha256"] == raw["png_sha256"], "OCR parent mismatch")
    else:
        check(parent is None, "unexpected derivation")
    root = f"{source}:{anchor.stream}:{anchor.pts}:{anchor.time_base}"
    if channel == "asr":
        root += ":pcm"
    row = dict(asset=source, channel=channel, scope=SCOPES[channel], method=method,
               anchor=asdict(anchor), span=span, raw=raw, payload=payload, quality=quality,
               history=history, ref=ref, parent=parent["id"] if parent else None, root=root)
    row["id"] = digest(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())
    return row


def expressed(row):
    """Finite fixture vocabulary. An unrecognised or ambiguous assertion is left unresolved."""
    if row["channel"] not in ("asr", "subtitle"):
        return None
    text = " ".join(row["payload"]["text"].lower().split()).rstrip(".")
    return {"i saved the document": "stored", "i did not save the document": "draft"}.get(text)


def hints(rows, source, request):
    return [r for r in rows if r["asset"] == source and expressed(r)
            and overlap(r["span"], request) != "disjoint"]


def nearest(frames, cue, request):
    """Choose by actual PTS in the intersection, never by nominal FPS."""
    start = max(F(cue["start"]), F(request["start"]))
    end = min(F(cue["end"]), F(request["end"]))
    candidates = [(abs(frame.start-(start+end)/2), i) for i, frame in enumerate(frames)
                  if start <= frame.start < end]
    return min(candidates)[1] if candidates else None


def evaluate(rows, source, request):
    clues = hints(rows, source, request)
    frames = {r["root"]: r for r in rows if r["channel"] == "visual" and r["asset"] == source
              and overlap(r["span"], request) == "nominal"}
    links = []
    for i, clue in enumerate(clues):
        for other in [*clues[i+1:], *frames.values()]:
            alignment = overlap(clue["span"], other["span"])
            if alignment == "disjoint" or clue["root"] == other["root"]:
                continue
            indicator = (expressed(other) if other["channel"] != "visual"
                         else other["payload"]["indicator"])
            relation = "unresolved"
            if alignment == "nominal" and indicator in ("draft", "stored"):
                relation = "consistent" if expressed(clue) == indicator else "conflict"
            links.append(dict(cue=clue["id"], other=other["id"], alignment=alignment,
                              relation=relation, other_channel=other["channel"]))
    visual = {e["relation"] for e in links if e["other_channel"] == "visual"}
    return dict(cues=[r["id"] for r in clues], links=links, visual_roots=len(frames),
                status_indicator=("conflict" if "conflict" in visual else
                                  "consistent" if "consistent" in visual else "unresolved"),
                button_press="unknown", persisted="unknown")
