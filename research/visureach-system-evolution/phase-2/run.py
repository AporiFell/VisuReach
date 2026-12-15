"""Run the phase-2 experiment against the actual baseline MCP, using synthetic inputs only."""
import argparse
import base64
from fractions import Fraction as F
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
import re
import tempfile

from PIL import Image

from contract import evaluate, hints, mapped, nearest, observation, outcome, window
from fixtures import RATE, SHIFT, SUPPORT, UTTERANCE, ZERO, check, digest, generate
from mcp import AUDIT, TREES, ToolFailure, server


def subtitle(clip, response):
    stamp = clip.cue
    item, = response["unfiltered_items"]
    check(response["source_sha256"] == clip.source and response["channel"] == "subtitle"
          and response["stream"]["index"] == stamp.stream, "subtitle source")
    check(F(str(response["source_time_offset"])) == clip.format_start
          and F(str(item["start_seconds"])) == stamp.start
          and F(str(item["end_seconds"])) == stamp.end, "subtitle mapping vs packet PTS")
    return observation(
        clip.source, "subtitle", "video_text_search", stamp, window(stamp.start, stamp.end, "1/1000"),
        dict(format_origin=str(clip.format_start), mcp_start=item["start_seconds"],
             mcp_end=item["end_seconds"], stream=response["stream"]),
        dict(text=item["text"]), "authored_caption",
        ["s:0 packet", "FFmpeg SRT", "add format.start_time", "check against packet PTS"],
        ref=response["result_ref"])


def speech_cue(clip, simulate=False):
    raw = dict(pcm_sha256=digest(clip.pcm), samples=len(clip.pcm)//2, rate=RATE)
    if simulate:
        method, text = "simulated", UTTERANCE
        span = mapped(clip.audio, 500, 2325, "1/1000", "1/4")
        raw.update(start=500, stop=2325, tick="1/1000")
        history = ["synthetic script", "assumed utterance range", "add first audio PTS"]
    else:
        from pocketsphinx import Decoder, get_model_path

        decoder = Decoder()
        decoder.start_utt()
        decoder.process_raw(clip.pcm, False, True)
        decoder.end_utt()
        hypothesis = decoder.hyp()
        if not hypothesis or not hypothesis.hypstr.strip():
            return None
        text = hypothesis.hypstr
        words = [dict(word=s.word, start=s.start_frame, end_inclusive=s.end_frame)
                 for s in decoder.seg() if not s.word.startswith(("<", "["))]
        check(bool(words), "ASR segment clock unavailable")
        tick = F(1, decoder.config["frate"])
        method = "pocketsphinx-" + version("pocketsphinx")
        folder = Path(get_model_path()) / "en-us"
        model_files = sorted(p for p in folder.rglob("*") if p.is_file())
        check(bool(model_files), "ASR model files unavailable")
        raw.update(words=words, tick=str(tick), model_sha256=digest(b"".join(
            p.relative_to(folder).as_posix().encode() + b"\0" + digest(p.read_bytes()).encode()
            for p in model_files)))
        span = mapped(clip.audio, words[0]["start"], words[-1]["end_inclusive"]+1, tick, "1/4")
        history = ["FFmpeg a:0 mono s16le", "local English decoder",
                   "inclusive final frame + 1", "add first audio PTS"]
    return observation(clip.source, "asr", method, clip.audio, span, raw, dict(text=text),
                       "simulated" if simulate else "uncalibrated_hypothesis", history)


def original(client, clip, index, response):
    envelope, image = response
    stamp = clip.frames[index]
    match = re.search(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)", envelope["text"])
    check(match and (int(match[1]), int(match[2])) == (stamp.pts, index)
          and clip.source[:16] in envelope["text"], "frame receipt")
    png = base64.b64decode(image["data"], validate=True)
    with Image.open(BytesIO(png)) as original_png:
        frame = original_png.convert("RGB")
    check(frame.tobytes() == clip.pixels(index), "original vs full sequential RGB decode")
    verification = client.value("claim_verify", evidence_ids=[match[3]])
    verified, = verification["items"]
    check(verification["video_sha256"] == clip.source and verification["source_integrity"] == "verified"
          and verified["frame"]["pts"] == stamp.pts and verified["frame"]["source_frame"] == index
          and verified["frame"]["time_base"] == stamp.time_base, "source PNG re-decode")
    marker = frame.crop((16, 16, 64, 64))
    colors = marker.getcolors(maxcolors=1)
    indicator = ({(192, 32, 32): "draft", (32, 144, 64): "stored"}.get(colors[0][1], "unknown")
                 if colors else "unknown")
    return observation(
        clip.source, "visual", "delivery_request", stamp, window(stamp.start, stamp.end),
        dict(source_frame=index, rgb_sha256=digest(frame.tobytes())),
        dict(indicator=indicator, roi_xywh=[16, 16, 48, 48], png_sha256=verified["original_sha256"],
             attachment_sha256=digest(png)),
        "synthetic_palette_only", ["v:0 PTS", "MCP attachment", "verify RGB", "claim_verify", "read marker"],
        ref=match[3])


def readout(clip, index, parent, result):
    stamp = clip.frames[index]
    frame = result["source_frame"]
    check((result["video_sha256"], frame["source_frame"], frame["pts"], frame["time_base"]) ==
          (clip.source, index, stamp.pts, stamp.time_base), "OCR source or clock mismatch")
    return observation(
        clip.source, "ocr", result["engine"], stamp, parent["span"],
        dict(png_sha256=result["png_sha256"], frame=frame),
        dict(items=result["items"]), "engine_scores_not_probabilities",
        ["same native PNG", "frame_ocr eng", "native TSV boxes"],
        parent=parent, ref=result["result_ref"])


def experiment(root, case, simulate=False):
    clip = generate(root / "media", case)
    rows, attempts = [], []
    request = window(clip.frames[0].start, clip.frames[-1].end)
    with server(root / "host", clip.path.parent) as client:
        schema = client.schemas["video_text_search"]
        check(client.version == "0.6.0" and schema["properties"]["channel"]["enum"] == ["subtitle", "asr"]
              and schema["required"] == ["channel"], "baseline contract")
        client.call("video_open", path=str(clip.path))
        client.call("observation_goal", goal="Compare the document status marker with a claim of saving")

        def attempt(name, why, **args):
            try:
                result = client.value(name, **args)
            except ToolFailure:
                result = {"status": "failed"}
            attempts.append(dict(tool=name, args=args, why=why, state=outcome(result),
                                 returned=result["status"], ref=result.get("result_ref")))
            return result

        query = dict(start=float(F(request["start"])), end=float(F(request["end"])), query="saved")
        caption = attempt("video_text_search", "locate a caption", channel="subtitle", **query)
        if caption.get("unfiltered_items"):
            rows.append(subtitle(clip, caption))
        if not hints(rows, clip.source, request):
            audio = attempt("video_text_search", "caption did not establish speech", channel="asr", **query)
            if audio["status"] != "failed":
                check(audio["channel"] == "asr" and audio["source_sha256"] == clip.source
                      and outcome(audio) == "dependency_missing", "expected unconfigured baseline Whisper")
            cue = speech_cue(clip, simulate)
            attempts.append(dict(tool="simulation" if simulate else "pocketsphinx",
                                 why="independent control for missing Whisper",
                                 state="hit" if cue else "checked_empty"))
            if cue:
                rows.append(cue)
        else:
            attempts.append(dict(tool="asr", state="not_run", why="caption already locates a frame"))

        for cue in hints(rows, clip.source, request):
            index = nearest(clip.frames, cue["span"], request)
            if index is None:
                attempts.append(dict(tool="delivery_request", state="not_run", why="no nominal frame"))
                continue
            pts = clip.frames[index].pts
            try:
                blocks = client.call("delivery_request", pts=[pts], reason="Check document indicator at text cue")
            except ToolFailure:
                attempts.append(dict(tool="delivery_request", args=dict(pts=[pts]), why=cue["id"],
                                     state="failed"))
                continue
            visual = original(client, clip, index, blocks)
            rows.append(visual)
            attempts.append(dict(tool="delivery_request", args=dict(pts=[pts]), why=cue["id"],
                                 state="hit", ref=visual["ref"]))
            attempts.append(dict(tool="claim_verify", why="verify native PNG", state="verified",
                                 ref=visual["ref"]))
            ocr = attempt("frame_ocr", "read the status label independently", pts=pts, language="eng")
            if outcome(ocr) == "hit":
                rows.append(readout(clip, index, visual, ocr))
        cited = [row for row in rows if row["ref"]]
        if cited:
            refs = client.value("evidence_reference", ids=[r["ref"] for r in cited])["items"]
            for row, ref in zip(cited, refs, strict=True):
                check(ref["id"] == row["ref"] and row["scope"] in ref["allowed_scopes"],
                      "unexpected public evidence scope")
            attempts.append(dict(tool="evidence_reference", why="verify scopes", state="verified"))
    return dict(schema="phase2.v1", case=case.name, source=clip.source, media_id="ew-"+clip.source,
                audit=AUDIT, speech_control="simulated" if simulate else "pocketsphinx",
                plugin_tree=TREES[AUDIT], request=request, attempts=attempts, observations=rows,
                finding=evaluate(rows, clip.source, request))


def summary(result):
    return dict(case=result["case"], source=result["source"], speech_control=result["speech_control"], attempts=[
        a["tool"] + "/" + a["state"] for a in result["attempts"]],
        channels=[(o["channel"], o["method"], o["span"], o["payload"]) for o in result["observations"]],
        finding=result["finding"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate", action="store_true", help="use an authored speech cue, no ASR")
    parser.add_argument("--detail", action="store_true", help="include synthetic local provenance")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        for case in (ZERO, SHIFT, SUPPORT):
            result = experiment(Path(temp) / case.name, case, args.simulate)
            print(json.dumps(result if args.detail else summary(result), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
