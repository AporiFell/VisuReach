"""Read-only rc.5 checks. Uses only generated inputs and explicit, pinned source trees."""
import argparse
from fractions import Fraction as F
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from contract import outcome
from fixtures import RATE, ZERO, SHIFT, check, execute, generate
from mcp import RC5, server, verify
from run import speech_cue, subtitle

EW = "323df669bb806984e18c25b3a75756504d646491"


def pinned(rc5, ew):
    plugin = verify(rc5, RC5)
    check(execute("git", "-C", ew, "rev-parse", "HEAD").decode().strip() == EW
          and not execute("git", "-C", ew, "status", "--porcelain"), "use a clean rc.5 engine")
    check(json.loads((plugin / "package.json").read_text())["version"] == "0.7.0-rc.5",
          "source manifest")
    return plugin


def worker(plugin):
    spec = importlib.util.spec_from_file_location("rc5_text", plugin / "python/evidence.py")
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(module)
    return module


def whisper_contract(module, root, clip, requested_start, fail=False):
    """Use real probe, seek, trim, rebase and SRT parser. Stub the unavailable recognizer only."""
    placeholder = root / "simulation.txt"
    placeholder.write_text("fixture only, never load as a model", encoding="utf8")
    audio = clip.audio.start
    start, end = max(requested_start, audio), audio + F(5, 2)
    params = dict(source=str(clip.path), channel="asr", ffmpeg="ffmpeg", ffprobe="ffprobe",
                  model=str(placeholder), start=float(requested_start), end=float(end), language="en")
    original = module.command
    checked = []

    def substitute(args, **kwargs):
        if args[0] == "ffprobe":
            return original(args, **kwargs)
        check(args[0] == "ffmpeg" and args[args.index("-map")+1] == "0:a:0", "ASR audio selection")
        if fail:
            raise subprocess.CalledProcessError(1, "simulated filter failure")
        af = args.index("-af")
        filters, whisper = args[af+1].split(",whisper=")
        check("language=en" in whisper and "destination=text.srt" in whisper, "Whisper options")
        check(F(args[args.index("-ss")+1]) == start-clip.format_start
              and filters == f"atrim=duration={float(end-start)},asetpts=PTS-STARTPTS",
              "seek/trim origin")
        pcm = execute(*args[:af], "-af", filters, "-f", "s16le", "-")
        first = int((start-audio)*RATE)
        last = int((end-audio)*RATE)
        check(pcm == clip.pcm[first*2:last*2], "selected PCM differs from sequential decode")
        # Deterministic synthetic cue beginning 800 ms into a:0 and extending beyond the cut.
        begin = 800 - int((start-audio)*1000)
        (Path(kwargs["cwd"]) / "text.srt").write_text(
            f"1\n00:00:00,{begin:03d} --> 00:00:03,000\nsimulated\n", encoding="utf8")
        checked.append(dict(pcm_samples=[first, last], local_srt_ms=[begin, 3000],
                            mapped_unclipped=[str(audio+F(4, 5)), str(start+3)],
                            clipped_end=str(end), guard="1/1000"))
        return ""

    with patch.object(module, "command", substitute):
        result = module.get_text_track(params)
    if fail:
        check(outcome(result) == "failed", "filter error did not survive")
        return "failed"
    item, = result["items"]
    check(len(checked) == 1 and F(str(result["source_time_offset"])) == start
          and abs(F(str(item["start_seconds"])) - audio - F(4, 5)) <= F(1, 1000)
          and F(str(item["end_seconds"])) == end, "rc.5 synthetic SRT mapping")
    return checked[0]


def check_case(root, case, rc5, ew, module):
    clip = generate(root / "media", case)
    with server(root / "host", clip.path.parent, rc5=rc5, evidenweftPath=str(ew)) as client:
        schema = client.schemas["video_text_search"]
        check(client.version == "0.7.0-rc.5" and not schema["required"]
              and schema["properties"]["channel"]["enum"] == ["auto", "subtitle", "asr"],
              "rc.5 contract")
        client.call("video_open", path=str(clip.path))
        origin = clip.frames[0].start
        request = dict(start=float(origin+F(7, 8)), end=float(origin+3), query="saved")
        auto = client.value("video_text_search", channel="auto", **request)
        caption = subtitle(clip, auto)
        check(outcome(auto) == "no_match" and auto["total"] == 0 and "subtitle_status" not in auto,
              "auto should return the nonmatching subtitle track")
        direct = client.value("video_text_search", channel="asr", **request)
        check(direct["channel"] == "asr" and outcome(direct) == "dependency_missing",
              "explicit ASR is unconfigured")
        tail = dict(start=float(clip.cue.end), end=float(origin+F(15, 4)))
        empty = client.value("video_text_search", channel="subtitle", **tail)
        fallback = client.value("video_text_search", **tail)
        check(outcome(empty) == "checked_empty" and fallback["channel"] == "asr"
              and fallback["subtitle_status"] == "completed" and outcome(fallback) == "dependency_missing",
              "half-open subtitle boundary and default auto fallback")
        cue = speech_cue(clip)
        saved, = [s for s in cue["raw"]["words"] if s["word"] == "saved"]
        keyword = [clip.audio.start + tick * F(cue["raw"]["tick"])
                   for tick in (saved["start"], saved["end_inclusive"]+1)]
        check(F(str(request["start"])) < keyword[1] and F(str(request["end"])) > keyword[0]
              and "saved" not in caption["payload"]["text"].lower(), "independent speech control")
    return dict(case=case.name, source=clip.source, auto=outcome(auto), selected=auto["channel"],
                direct_asr=outcome(direct), boundary_subtitle=outcome(empty),
                boundary_auto=fallback["channel"], control=cue["method"], saved=list(map(str, keyword)),
                simulated_whisper=[whisper_contract(module, root, clip, t) for t in
                                   (origin, clip.audio.start+F(1, 4))],
                simulated_failure=whisper_contract(module, root, clip, origin, fail=True))


def paths():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rc5", type=Path)
    parser.add_argument("ew", type=Path)
    args = parser.parse_args()
    rc5, ew = args.rc5.resolve(), args.ew.resolve()
    return rc5, ew, pinned(rc5, ew)


if __name__ == "__main__":
    rc5, ew, plugin = paths()
    module = worker(plugin)
    with tempfile.TemporaryDirectory() as temp:
        with server(Path(temp) / "classic", Path(temp), rc5=rc5, ic01=False) as classic:
            check(classic.version == "0.6.0"
                  and "auto" in classic.schemas["video_text_search"]["properties"]["channel"]["enum"],
                  "rc.5 classic reports 0.6.0 but exposes auto")
        for case in (ZERO, SHIFT):
            result = check_case(Path(temp)/case.name, case, rc5, ew, module)
            print(json.dumps(result, sort_keys=True), flush=True)
