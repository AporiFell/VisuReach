"""Source-only, local Phase 5 lab. Reuse the Phase 2 stdio client and independent decoder."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase-2"))
from fixtures import SHIFT, Clip, check, digest, execute, ffmpeg, generate
from mcp import AUDIT, BASE, PLUGIN, RC5, TREES, Client, verify

TAG = "2f17ed1264834245d5c634ecf30baaf47f4996d4"
MAIN = "b961c696e121abcf7bd72f7f55fea20b4922d655"
EW = "323df669bb806984e18c25b3a75756504d646491"
PL = "9e212088c930bce2e02d24ef74dbc337ab0a0726"
VERSIONS = dict(tag="0.6.0", audit="0.6.0", main="0.6.1", rc5="0.7.0-rc.5")


def git(root, *args):
    return execute("git", "-C", root, *args).decode().strip()


def pin(args):
    for folder, sha in [(args.tag, TAG), (args.main, MAIN), (args.rc5, RC5),
                        (args.ew, EW), (args.pl, PL)]:
        check(git(folder, "rev-parse", "HEAD") == sha and not git(folder, "status", "--porcelain"),
              "require clean pinned source checkouts")
    prev = str((HERE.parent / "phase-2").relative_to(BASE))
    check(git(BASE, "rev-parse", "HEAD:" + prev) == "9f026cd5db7bfbf27e449fa5cbbe64637ff9becf"
          and not git(BASE, "status", "--porcelain", "--", prev), "phase 2 changed")
    check(git(BASE, "rev-parse", AUDIT + ":" + PLUGIN) == TREES[AUDIT], "baseline")
    plugins = dict(tag=args.tag / "plugin", audit=verify(BASE, AUDIT),
                   main=args.main / PLUGIN, rc5=verify(args.rc5, RC5))
    identities = {}
    for name, plugin in plugins.items():
        pkg = json.loads((plugin / "package.json").read_text())
        check(pkg["version"] == VERSIONS[name], "source manifest")
        files = ["package.json", "index.js", "mcp_stdio.js"]
        if name == "rc5":
            files += ["ic01_plugin.js", "verify_media.mjs", "verify_ic01.mjs", "download.js"]
        identities[name] = dict(source_commit=AUDIT if name == "audit" else git(plugin, "rev-parse", "HEAD"),
                                tree=git(plugin, "rev-parse", "HEAD:" + plugin.name),
                                package=pkg["name"], version=pkg["version"], installed_artifact=None,
                                source_file_sha256={f: digest((plugin/f).read_bytes()) for f in files})
    identities["rc5"]["engines"] = {
        "EvidenWeft": {"source_commit": EW, "evidenweft_runtime": git(args.ew, "rev-parse", "HEAD:evidenweft_runtime"),
                       "p1": git(args.ew, "rev-parse", "HEAD:p1")},
        "PrediLoom": {"source_commit": PL, "prediloom": git(args.pl, "rev-parse", "HEAD:prediloom")}}
    return plugins, identities


def env():
    clean = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for key in ["PYTHONPATH", "PREDILOOM_PATH", "EVIDENWEFT_PATH"]:
        clean.pop(key, None)
    return clean


@contextmanager
def session(plugin, root, media, args, **extra):
    root.mkdir()
    scratch = root / "scratch"
    scratch.mkdir()
    config = dict(cacheDir=str(root/"cache"), pythonPath=sys.executable,
                  ffmpegPath=shutil.which("ffmpeg"), **extra)
    if plugin.parent == args.rc5:
        config.update(evidenweftPath=str(args.ew), prediloomPath=str(args.pl))
    cfg = root / "config.json"
    cfg.write_text(json.dumps(config))
    with subprocess.Popen(["node", plugin/"mcp_stdio.js", cfg, media], cwd=root,
                          env=dict(env(), TMPDIR=str(scratch)), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            c = Client(process)
            meta = c.rpc("initialize", protocolVersion="2025-11-25", capabilities={},
                         clientInfo=dict(name="phase5", version="1"))
            c.version = meta["serverInfo"]["version"]
            check(meta["capabilities"]["tools"]["listChanged"] is False, "expected static stdio")
            tools = c.rpc("tools/list")["tools"]
            c.tools = {t["name"]: t["inputSchema"] for t in tools}
            check(len(tools) == len(c.tools) and all(t["description"] for t in tools), "tool list")
            c.registry = digest(json.dumps(tools, sort_keys=True, ensure_ascii=False).encode())
            c.root = root
            yield c
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    check(process.returncode == 0, "stdio exit")
    check(not list(scratch.iterdir()), "temporary worker files remain")


def events(root, event):
    return [row for path in (root/"cache"/"active-journal-v3").glob("*.jsonl")
            for line in path.read_text().splitlines() if line.strip()
            if (row := json.loads(line))["event"] == event]


CAPTIONS = {"eng": ("Review menu", "Save sample"), "zho": ("复核菜单", "保存样本")}


def streams(path):
    probe = json.loads(execute("ffprobe", "-v", "error", "-show_data_hash", "sha256",
        "-show_entries", "packet=stream_index,pts,duration,data_hash:stream=index,codec_name,"
        "time_base,codec_type:stream_tags=language:stream_disposition=default", "-of", "json", path))
    rows = {}
    for stream in probe["streams"]:
        key = stream.get("tags", {}).get("language", stream["codec_type"])
        check(key not in rows and stream["time_base"] == "1/1000", "unexpected stream")
        packets = [(p["pts"], p["duration"], p["data_hash"]) for p in probe["packets"]
                   if p["stream_index"] == stream["index"]]
        rows[key] = (stream["codec_name"], stream["disposition"]["default"], packets)
    return rows


def media_set(media):
    media.mkdir()
    seed = generate(media / "seed", SHIFT)
    for lang, (a, b) in CAPTIONS.items():
        (media / f"{lang}.srt").write_text(
            f"1\n00:00:00,000 --> 00:00:00,750\n{a}\n\n2\n00:00:01,625 --> 00:00:02,375\n{b}\n",
            encoding="utf8")
    pair = {}
    for first, second in (("eng", "zho"), ("zho", "eng")):
        path = media / f"{first}.mkv"
        ffmpeg("-copyts", "-i", seed.path, "-itsoffset", "5.375", "-i", media/"eng.srt",
               "-itsoffset", "5.375", "-i", media/"zho.srt", "-map", "0:v:0", "-map", "0:a:0",
               "-map", "1:s" if first == "eng" else "2:s", "-map", "2:s" if first == "eng" else "1:s",
               "-metadata:s:s:0", "language="+first, "-metadata:s:s:1", "language="+second,
               "-disposition:s:0", "0", "-disposition:s:1", "0", "-c", "copy", "-fflags", "+bitexact", path)
        clip = Clip(path)
        check(clip.rgb == seed.rgb and clip.pcm == seed.pcm and clip.frames == seed.frames
              and clip.audio == seed.audio and clip.format_start == 5, "AV changed")
        rows = streams(path)
        check(list(rows) == ["video", "audio", first, second], "mux order")
        for lang in CAPTIONS:
            codec, default, packets = rows[lang]
            check(codec == "subrip" and not default and packets == [
                (pts, 750, "SHA256:" + digest(text.encode()))
                for pts, text in zip([5375, 7000], CAPTIONS[lang], strict=True)], "subtitle packets")
        pair[first] = clip
    check(pair["eng"].source != pair["zho"].source and
          streams(pair["eng"].path) == streams(pair["zho"].path), "packet equality by track")
    for name, extra in [("av", ["-map", "0:a:0"]), ("video", [])]:
        ffmpeg("-copyts", "-i", seed.path, "-map", "0:v:0", *extra, "-c", "copy",
               "-fflags", "+bitexact", media / f"{name}.mkv")
    return seed, pair
