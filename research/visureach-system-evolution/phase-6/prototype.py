"""In-memory evidence projection for a caller-selected trace. No plugin registration or model."""
from base64 import b64decode
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from time import perf_counter
from uuid import uuid4

from PIL import Image

from verify_entries import check, digest
from lab import Clip, ffmpeg, git
from fixtures import SIZE, picture

STATE = "44bb951d51fbf0de272376a2d13255f0f52adc73"
ROI = (16, 16, 48, 48)
CLOCK = tuple(range(5000, 7000, 250))
TARGET = 5750


def binding(module_root):
    check(git(module_root, "rev-parse", "HEAD") == STATE and
          not git(module_root, "status", "--porcelain"), "use pinned EW research state")
    sys.path.insert(0, str(module_root / "research/visureach-system-evolution/phase-4"))
    from evidence_state import Evidence, Scope
    return lambda clip: Evidence(Scope(clip.source, uuid4().hex, "marker", 1, "1/1000",
                                       CLOCK, CLOCK[0], 7000, ROI))


def fixture(folder, obscured=False):
    """Two short positive states, with an earlier one outside the subtitle interval."""
    folder.mkdir()
    frames = []
    for i in range(len(CLOCK)):
        rgb = picture(i, "STORED" if i in (1, 3) else "DRAFT")
        if obscured and i == 1:
            image = Image.frombytes("RGB", SIZE, rgb)
            image.paste((128, 128, 128), (16, 16, 64, 64))
            rgb = image.tobytes()
        frames.append(rgb)
    path = folder / "marker.mkv"
    cue = folder / "cue.srt"
    cue.write_text("1\n00:00:00,500 --> 00:00:01,000\nI saved the document\n", encoding="utf8")
    ffmpeg("-copyts", "-itsoffset", "5", "-f", "rawvideo", "-pixel_format", "rgb24",
           "-video_size", "640x320", "-framerate", "4", "-i", "-",
           "-itsoffset", "5", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=2",
           "-itsoffset", "5", "-i", cue, "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
           "-c:v", "ffv1", "-pix_fmt", "bgr0", "-threads", "1", "-c:a", "pcm_s16le",
           "-c:s", "srt", "-fflags", "+bitexact", "-flags:v", "+bitexact", path,
           data=b"".join(frames))
    clip = Clip(path)
    check(clip.rgb == b"".join(frames) and clip.pcm == bytes(64000)
          and tuple(f.pts for f in clip.frames) == CLOCK
          and all(f.time_base == "1/1000" for f in clip.frames)
          and clip.cue.start == 5.5 and clip.cue.end == 6, "independent clock/pixel check")
    return clip


def projection(book):
    return dict(exists=book.answer("exists").status, first=book.answer("first").status,
                earliest_seen=book.answer("first").witness, gaps=book.gaps(),
                unreadable=book.unreadable, persistence=book.answer("persistence").status)


def images(c, clip, book, ticks):
    envelope, *blocks = c.call("delivery_request", pts=ticks, reason="Inspect the top left status marker")
    delivered = perf_counter()
    stamps = re.findall(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)", envelope["text"])
    check(clip.source[:16] in envelope["text"] and sorted(int(s[0]) for s in stamps) == sorted(ticks),
          "original delivery")
    markers, pixels = [], {}
    for (pts, index, ref), block in zip(stamps, blocks, strict=True):
        t, i = int(pts), int(index)
        check(0 <= i < len(CLOCK) and CLOCK[i] == t and block["mimeType"] == "image/png", "slot")
        data = b64decode(block["data"], validate=True)
        with Image.open(BytesIO(data)) as png:
            rgb = png.convert("RGB")
        raw = rgb.tobytes()
        check(rgb.size == SIZE and raw == clip.pixels(i), "full independent RGB")
        colors = rgb.crop((16, 16, 64, 64)).getcolors(1)
        marker = {(192, 32, 32): "draft", (32, 144, 64): "stored"}.get(
            colors[0][1] if colors else None, "unreadable")
        markers.append((t, ref, marker))
        pixels[t] = dict(rgb=digest(raw), attachment=digest(data), marker=marker)
    proof = c.value("claim_verify", evidence_ids=[ref for _, ref, _ in markers])
    book.receive(book.scope, ROI, proof, markers)
    for t in pixels:
        pixels[t]["native"] = book.visual[t][2]
    return pixels, delivered


def followup(c, clip, book):
    marker, parent, native = book.visual[TARGET]
    text = c.value("frame_ocr", pts=TARGET, language="eng")
    check(text["status"] == "completed" and text["source_frame"]["pts"] == TARGET
          and text["video_sha256"] == clip.source and text["png_sha256"] == native
          and text["items"][0]["text"] == "STORED", "OCR")
    desc, image = c.call("evidence_crop", evidence_id=parent, native_xywh=list(ROI), scale=1,
                         reason="Check the same green marker at native resolution")
    row, data = json.loads(desc["text"]), b64decode(image["data"], validate=True)
    check(row["parent_evidence_id"] == parent and row["parent_png_sha256"] == native
          and row["attachment_sha256"] == digest(data) and row["video_sha256"] == clip.source
          and tuple(row["native_xywh"]) == ROI, "crop lineage")
    with Image.open(BytesIO(data)) as png:
        check(png.size == (48, 48) and png.convert("RGB").tobytes() == bytes((32, 144, 64))*48*48
              and marker == "stored", "crop pixels")
    refs = c.value("evidence_reference", ids=[parent, row["derived_id"], text["result_ref"]])
    check([r["allowed_scopes"] for r in refs["items"]] ==
          [["visual", "visual_region"], ["visual_region"], ["ocr_text"]], "scopes")
    return dict(ocr=text["items"], crop=digest(data))


def catalog(c, end):
    block, = c.call("catalog_search", dimension="D2", start=5, end=end, mode="earliest", page_size=30)
    text = block["text"]
    pts = [int(p) for p in re.findall(r"\bpts=(-?\d+) ", text)]
    check(len(pts) == int(text.split()[0]) and "next_cursor=" not in text
          and all(p in CLOCK and p <= end * 1000 for p in pts), "catalog projection")
    return pts


def play(c, clip, new_book, mode, start):
    check(mode in ("direct", "stop", "full"), "trace")
    book = new_book(clip)
    c.call("video_open", path=str(clip.path))
    c.call("observation_goal", goal="Check green marker presence and distinguish earliest visible time")
    if mode != "direct":
        cue = c.value("video_text_search", channel="subtitle", query="saved", start=5, end=6.75)
        book.track(book.scope, "subtitle", cue)
        check(book.text["subtitle"][:2] == ("cue", (5500, TARGET)) and not book.visual
              and cue["stream"]["index"] == clip.cue.stream and cue["source_time_offset"] == 5
              and cue["items"] == [dict(start_seconds=5.5, end_seconds=6, text="I saved the document")],
              "exact subtitle only locates")
    pixels, delivered = images(c, clip, book, [TARGET])
    verified = perf_counter()
    before = projection(book)
    check(before == dict(exists="present", first="unknown", earliest_seen=TARGET,
                         gaps=[(5000, 5500), (6000, 6750)], unreadable=(), persistence="unknown"),
          "insufficient earlier coverage")
    state = dict(initial=before, pixels=pixels)
    if mode != "direct":
        state["caption"] = cue["items"]
    if mode == "full":
        first = catalog(c, 5.75)
        check(first == catalog(c, 5.75), "repeated catalog")
        state["D2"] = [first, catalog(c, 6.75)]
        state["derived"] = followup(c, clip, book)
        more, _ = images(c, clip, book, [p for p in CLOCK if p != TARGET])
        pixels.update(more)
        check(set(pixels) == set(CLOCK) and book.slots == len(CLOCK), "coverage")
        state["after"] = projection(book)
        check(state["after"] == dict(exists="present", first="unknown" if book.unreadable else "first",
                                     earliest_seen=5750 if book.unreadable else 5250, gaps=[],
                                     unreadable=book.unreadable, persistence="unknown"), "first")
    return state, dict(delivery_ms=round(1000*(delivered-start), 2),
                       verified_ms=round(1000*(verified-start), 2))
