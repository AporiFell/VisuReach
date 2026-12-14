"""Additional local recovery and source-clock checks on synthetic material."""
from base64 import b64decode
from fractions import Fraction as F
from io import BytesIO
import json
import shutil
import subprocess
import sys

from PIL import Image
from lab import HERE, check, digest, env, events, execute
from compare import whisper_contract, worker


def recovery(plugin, root, args, clip, action):
    cache, scratch = root/"cache", root/"scratch"
    cache.mkdir(parents=True)
    scratch.mkdir()
    cfg = dict(cacheDir=str(cache), pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"))
    if plugin.parent == args.rc5:
        cfg.update(ic01=True, disclosureMode="dynamic", evidenweftPath=str(args.ew),
                   prediloomPath=str(args.pl))
    target = root/"config.json"
    target.write_text(json.dumps(cfg))
    p = subprocess.run(["node", HERE/"recovery.mjs", target, plugin, clip.path, clip.source, action],
                       env=dict(env(), TMPDIR=str(scratch)), capture_output=True, timeout=90, check=True)
    value = json.loads(p.stdout)
    check(not list(scratch.iterdir()) and
          [(row["video_sha256"], row["reused_index"]) for row in events(root, "video_open")] ==
          [(clip.source, False), (clip.source, True)], "retry ledger")
    check(len(value["initial"]) == (12 if plugin.parent == args.rc5 else 32), "initial registration")
    if action == "cancel":
        check(value["checkpoints_after_abort"] == 1, "missed staging")
    return value


def simulate(plugin, root, clip):
    # Real worker and real FFmpeg cuts. Only the recognizer is replaced by Phase 2 synthetic SRT.
    root.mkdir()
    module = worker(plugin)
    start = clip.frames[0].start
    cuts = [whisper_contract(module, root, clip, t) for t in [start, clip.audio.start + F(1, 4)]]
    failure = whisper_contract(module, root, clip, start, fail=True)
    return dict(simulated_srt=cuts, simulated_filter_status=failure, whisper_inference=False)


def ocr_control(c, clip, missing=False):
    c.call("video_open", path=str(clip.path))
    c.call("observation_goal", goal="Read printed state")
    pts = clip.frames[8].pts
    bad = c.value("frame_ocr", pts=pts, language="eng" if missing else "phase5_uninstalled")
    check(bad["status"] == ("dependency_missing" if missing else "failed")
          and not bad.get("items") and bad["video_sha256"] == clip.source, "OCR error classification")
    if not missing:
        ok = c.value("frame_ocr", pts=pts, language="eng")
        check(ok["status"] == "completed" and ok["items"][0]["text"] == "DRAFT", "OCR retry")
    return dict(status=bad["status"], retried_eng=not missing)


def live(c, plugin, db, clip):
    args = [sys.executable, "-B", plugin/"python/live_ingest.py", "--db", db,
            "--video", clip.path, "--speed", "0"]
    check(c.version == "0.5.0" and "video_open" not in c.tools, "live registry")
    execute(*args, "--frames", "6", "--drop-frame", "2")
    before = c.value("live_status")
    check(before["available_originals"] == 5 and not before["closed"]
          and before["missing_pts_ranges"] == [[5500, 5500]]
          and before["committed_through_pts"] == 6250, "committed watermark")
    first, = c.call("live_read", pts_list=[5500, 7000])
    check(json.loads(first["text"])["no_original_at_requested_pts"] == [5500, 7000], "pre-resume gaps")

    def read():
        msg, image = c.call("live_read", pts_list=[5500, 7000])
        payload = json.loads(msg["text"])
        original, = payload["originals"]
        data = b64decode(image["data"], validate=True)
        check(original["pts"] == 7000 and original["source_png_sha256"] == digest(data)
              and payload["no_original_at_requested_pts"] == [5500], "gap and resumed original")
        with Image.open(BytesIO(data)) as png:
            check(png.convert("RGB").tobytes() == clip.pixels(8), "live pixels")

    execute(*args)
    after = c.value("live_status")
    check(after["closed"] and after["available_originals"] == 15 and after["committed_through_pts"] == 8750
          and after["source_sha256"] == clip.source and after["time_base"] == "1/1000"
          and after["missing_pts_ranges"] == before["missing_pts_ranges"], "live resume")
    read()
    return dict(tools=sorted(c.tools), tools_list_sha256=c.registry, version=c.version,
                committed=[6250, 8750], gap=5500, recovered_pts=7000)


def upstream(plugin, args, root):
    # The upstream verifier owns its output tree. Only pass a new child of the lab.
    output = root / "official"
    check(not output.exists(), "fresh verifier target")
    subprocess.run(["node", plugin/"verify_ic01.mjs", output, sys.executable], cwd=root,
                   env=dict(env(), EVIDENWEFT_PATH=str(args.ew), PREDILOOM_PATH=str(args.pl)),
                   timeout=300, capture_output=True, check=True)
    row = json.loads((output/"e2e-summary.json").read_text())
    fields = ("dynamic_initial_tools", "static_fallback_tools", "mcp_tools",
              "explicit_image_attachments", "metadata_auto_attachments")
    check(row["passed"] and [row[k] for k in fields] == [12, 42, 42, 4, 0], "IC-01 verifier")
    return {k: row[k] for k in (*fields, "video_sha256", "time_base")}
