"""Original development fixtures only. The generator is independent of the MCP clock."""
from dataclasses import dataclass
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont


def execute(*argv, data=None):
    return subprocess.run(argv, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=45).stdout


def digest(data):
    return sha256(data).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def ffmpeg(*args, data=None):
    return execute("ffmpeg", "-nostdin", "-v", "error", *args, data=data)


@dataclass(frozen=True)
class Case:
    name: str
    video_ms: int
    audio_ms: int
    subtitle_ms: int
    caption: str = "Review the menu"
    state: str = "DRAFT"


ZERO = Case("zero", 0, 0, 0)
SHIFT = Case("shift", 5000, 5625, 5375)
SUPPORT = Case("indicator", 0, 0, 0, "I saved the document", "STORED")
SIZE = (640, 320)
RATE = 16000
UTTERANCE = "I saved the document"


def picture(index, state):
    frame = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(frame)
    draw.rectangle((16, 16, 63, 63), fill={"DRAFT": "#c02020", "STORED": "#209040"}[state])
    draw.text((320, 160), state, fill="black", anchor="mm",
              font=ImageFont.truetype("DejaVuSans-Bold.ttf", 82))
    # Make every image distinct, even while the document status is constant.
    draw.rectangle((10 + index * 38, 298, 40 + index * 38, 305), fill="#39485a")
    return frame.tobytes()


def speech():
    return ffmpeg("-f", "lavfi", "-i", f"flite=text={UTTERANCE}:voice=rms",
                  "-af", "adelay=500,apad=pad_dur=0.75", "-ar", str(RATE),
                  "-ac", "1", "-f", "s16le", "-")


def generate(root, case):
    """4 s of lossless RGB, mono PCM and a single authored SRT packet."""
    root.mkdir(parents=True, exist_ok=True)
    pcm = speech()
    samples = root / "speech.pcm"
    samples.write_bytes(pcm)
    srt = root / "caption.srt"
    srt.write_text(f"1\n00:00:00,000 --> 00:00:02,750\n{case.caption}\n", encoding="utf8")
    path = root / (case.name + ".mkv")
    images = [picture(i, case.state) for i in range(16)]
    ffmpeg("-copyts", "-itsoffset", str(case.video_ms / 1000), "-f", "rawvideo",
           "-pixel_format", "rgb24", "-video_size", "640x320", "-framerate", "4", "-i", "-",
           "-itsoffset", str(case.audio_ms / 1000), "-f", "s16le", "-ar", str(RATE),
           "-ac", "1", "-i", samples, "-itsoffset", str(case.subtitle_ms / 1000), "-i", srt,
           "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0", "-c:v", "ffv1",
           "-pix_fmt", "bgr0", "-c:a", "pcm_s16le", "-c:s", "srt", "-fflags", "+bitexact",
           "-flags:v", "+bitexact", "-threads", "1", path, data=b"".join(images))
    clip = Clip(path)
    check([v.start for v in clip.frames] == [F(case.video_ms + i*250, 1000) for i in range(16)],
          "authored video clock differs from demux")
    check(clip.audio.start == F(case.audio_ms, 1000) and clip.pcm == pcm, "PCM offset or data")
    check(clip.cue.start == F(case.subtitle_ms, 1000) and clip.cue.end-clip.cue.start == F(11, 4),
          "subtitle packet offset or duration")
    check(clip.rgb == b"".join(images), "lossless RGB check")
    return clip


@dataclass(frozen=True)
class Stamp:
    stream: int
    pts: int
    time_base: str
    duration: int

    @property
    def start(self):
        return self.pts * F(self.time_base)

    @property
    def end(self):
        return self.start + self.duration * F(self.time_base)


class Clip:
    """Obtain raw packet/frame clocks separately from both product implementations."""

    def __init__(self, path: Path):
        self.path = path
        self.source = digest(path.read_bytes())
        info = json.loads(execute(
            "ffprobe", "-v", "error", "-show_entries",
            "stream=index,codec_type,time_base,sample_rate:packet=stream_index,pts,duration:format=start_time",
            "-of", "json", path))
        self.format_start = F(info["format"]["start_time"])
        streams = {s["codec_type"]: s for s in info["streams"]}

        def stamp(row, kind):
            s = streams[kind]
            return Stamp(s["index"], row["pts"], s["time_base"], row["duration"])

        def packets(kind):
            return [stamp(r, kind) for r in info["packets"]
                    if r["stream_index"] == streams[kind]["index"]]

        video = json.loads(execute("ffprobe", "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "frame=pts,duration", "-of", "json", path))
        self.frames = [stamp(row, "video") for row in video["frames"]]
        audio = packets("audio")
        self.audio, self.cue = audio[0], packets("subtitle")[0]
        self.pcm = ffmpeg("-i", path, "-map", "0:a:0", "-f", "s16le", "-")
        self.rgb = ffmpeg("-i", path, "-map", "0:v:0", "-fps_mode", "passthrough",
                          "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
        check(int(streams["audio"]["sample_rate"]) == RATE, "unexpected PCM rate")
        check(all(a.end == b.start for a, b in zip(audio, audio[1:])), "discontinuous PCM")
        check(abs(audio[-1].end-self.audio.start-F(len(self.pcm), 2*RATE)) <= F(1, 1000),
              "audio clock drift")

    def pixels(self, index):
        size = SIZE[0] * SIZE[1] * 3
        return self.rgb[index * size:(index + 1) * size]
