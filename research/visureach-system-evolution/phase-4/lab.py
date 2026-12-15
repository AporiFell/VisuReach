"""Pinned local-only clients and original synthetic development inputs."""
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
GROUP = HERE.parents[3]
RESEARCH = Path("research/visureach-system-evolution/phase-4")
PL = GROUP / "PrediLoom"
EW = GROUP / "EvidenWeft"
sys.path[:0] = [str(HERE.parent/"phase-2"), str(PL / RESEARCH), str(PL), str(EW / RESEARCH)]
from fixtures import Clip, SIZE, check, digest, execute, ffmpeg, picture  # noqa: E402
from mcp import AUDIT, BASE, RC5, TREES, Client, verify  # noqa: E402

IC_PL = "9e212088c930bce2e02d24ef74dbc337ab0a0726"
IC_EW = "323df669bb806984e18c25b3a75756504d646491"


def pin(path, sha):
    check(execute("git", "-C", path, "rev-parse", "HEAD").decode().strip() == sha
          and not execute("git", "-C", path, "status", "--porcelain"), "unexpected checkout")


# The advisory modules and the earlier client helpers are research dependencies, not plug-ins.
pin(PL, "92ba4128f3ffb2a328408923cefff536b4d17df1")
pin(EW, "44bb951d51fbf0de272376a2d13255f0f52adc73")
prior = "research/visureach-system-evolution/phase-2"
check(execute("git", "-C", BASE, "rev-parse", "HEAD:" + prior).decode().strip()
      == "9f026cd5db7bfbf27e449fa5cbbe64637ff9becf"
      and not execute("git", "-C", BASE, "status", "--porcelain", "--", prior), "phase-2 dependency drift")


class Meter(Client):
    def __init__(self, proc):
        super().__init__(proc)
        self.calls = []

    def call(self, name, **args):
        start = time.perf_counter()
        blocks = super().call(name, **args)
        ms = 1000*(time.perf_counter()-start)
        text = sum(len(b["text"].encode()) for b in blocks if b["type"] == "text")
        images = [b for b in blocks if b["type"] == "image"]
        if name not in ("delivery_request", "source_resample", "evidence_crop"):
            check(not images, "unexpected metadata attachment")
        self.calls.append(dict(name=name, ms=ms, text_bytes=text, images=len(images),
                               base64_bytes=sum(len(b["data"]) for b in images)))
        return blocks


@contextmanager
def session(root, media, comparison=None, **overrides):
    """Use default compact rendering and purpose gate. Never enable URL access."""
    root.mkdir(parents=True)
    config = dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                  cacheDir=str(root/"cache"), **overrides)
    if comparison:
        pin(comparison / "PrediLoom", IC_PL)
        pin(comparison / "EvidenWeft", IC_EW)
        pin(comparison / "dsh-visureach", RC5)
        plugin = verify(comparison/"dsh-visureach", RC5)
        config.update(evidenweftPath=str(comparison/"EvidenWeft"),
                      prediloomPath=str(comparison/"PrediLoom"))
    else:
        plugin = verify(BASE, AUDIT)
    cfg = root/"config.json"
    cfg.write_text(json.dumps(config))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for key in ("PYTHONPATH", "PREDILOOM_PATH", "EVIDENWEFT_PATH"):
        env.pop(key, None)
    with subprocess.Popen(["node", plugin/"mcp_stdio.js", cfg, media], cwd=root, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            c = Meter(proc)
            meta = c.rpc("initialize", protocolVersion="2025-11-25", capabilities={},
                         clientInfo=dict(name="phase4", version="1"))
            c.version = meta["serverInfo"]["version"]
            tools = c.rpc("tools/list")["tools"]
            c.tools = {t["name"]: t for t in tools}
            check(len(c.tools) == len(tools) and all(t["description"] for t in tools), "registry")
            c.catalog_hash = digest(json.dumps(tools, sort_keys=True, ensure_ascii=False).encode())
            yield c
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


@dataclass(frozen=True)
class Scene:
    name: str
    green: tuple = ()
    occluded: tuple = ()
    caption: str = "I saved the document"
    blank_off: bool = False


SCENES = (
    Scene("aligned", (6,)),
    Scene("late", (13,)),
    Scene("miss", (3,), caption="Review the menu"),
    Scene("outside", (1, 15), caption="Review the menu"),
    Scene("earlier", (2, 6)),
    Scene("obscured", (6,), (2,)),
    Scene("blank_off", (8, 9), caption="Review the menu", blank_off=True),
    Scene("at_start", (0,)),
)
ROI = (16, 16, 48, 48)


def fixture(folder, scene):
    """Two seconds starting at 5 s, 8 fps FFV1. A decoy green patch is outside the ROI."""
    from PIL import Image, ImageDraw
    folder.mkdir(parents=True)
    frames = []
    for i in range(16):
        image = Image.frombytes("RGB", SIZE, picture(i, "STORED" if i in scene.green else "DRAFT"))
        draw = ImageDraw.Draw(image)
        draw.rectangle((560, 16, 607, 63), fill="#209040")
        if scene.blank_off:
            # Stable high-texture reference. Only the indicator and progress bar move.
            draw.rectangle((0, 72, 639, 280), fill="white")
            for j in range(70):
                x, y = 8 + (j*73)%608, 80 + (j*37)%170
                draw.rectangle((x, y, x+10, y+12), fill="black")
            if i not in scene.green:
                draw.rectangle((16, 16, 63, 63), fill="white")
        if i in scene.occluded:
            draw.rectangle((16, 16, 63, 63), fill="#808080")
        frames.append(image.tobytes())
    samples = folder / "silence.pcm"
    samples.write_bytes(bytes(64000))
    srt = folder/"cue.srt"
    srt.write_text(f"1\n00:00:00,500 --> 00:00:01,000\n{scene.caption}\n", encoding="utf8")
    path = folder/"synthetic.mkv"
    ffmpeg("-copyts", "-itsoffset", "5", "-f", "rawvideo", "-pixel_format", "rgb24",
           "-video_size", "640x320", "-framerate", "8", "-i", "-",
           "-itsoffset", "5", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", samples,
           "-itsoffset", "5", "-i", srt, "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
           "-c:v", "ffv1", "-pix_fmt", "bgr0", "-c:a", "pcm_s16le", "-c:s", "srt",
           "-fflags", "+bitexact", "-flags:v", "+bitexact", "-threads", "1", path,
           data=b"".join(frames))
    clip = Clip(path)
    check(clip.rgb == b"".join(frames) and clip.pcm == samples.read_bytes(), "source round trip")
    check([f.pts for f in clip.frames] == list(range(5000, 7000, 125))
          and all(f.time_base == "1/1000" for f in clip.frames), "clock")
    check((clip.cue.start, clip.cue.end) == (Fraction(11, 2), 6), "cue clock")
    return clip
