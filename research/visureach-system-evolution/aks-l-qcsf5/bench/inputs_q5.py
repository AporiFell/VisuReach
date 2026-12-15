"""Generated inputs, not downloaded assets or evidence of natural-video scaling."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess


# seconds, frames per second, codec. Continuous generator, never video looping.
SOURCES = {"short": (12, 5, "h264"), "intra": (12, 5, "ffv1"),
           "minute": (60, 5, "h264"), "hour": (3600, 2, "h264")}
SIZE = (128, 96)


def digest(path):
    with path.open("rb") as src:
        h = sha256()
        for block in iter(lambda: src.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ensure(value, message):
    if not value:
        raise ValueError(message)


def prepare(name, folder):
    seconds, fps, codec = SOURCES[name]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + (".mp4" if codec == "h264" else ".mkv"))
    w, h = SIZE
    options = ["-c:v", "libx264", "-crf", "20", "-preset", "ultrafast",
               "-g", "12", "-keyint_min", "12", "-sc_threshold", "0",
               "-video_track_timescale", "1000"] if codec == "h264" else [
               "-c:v", "ffv1", "-level", "3", "-g", "1"]
    args = ["ffmpeg", "-nostdin", "-n", "-v", "error", "-f", "lavfi", "-i",
            f"testsrc2=size={w}x{h}:rate={fps}:duration={seconds}", "-an", "-threads", "1",
            "-flags:v", "+bitexact", "-fflags", "+bitexact", "-map_metadata", "-1"]
    subprocess.run(args + options + [path], check=True)
    base = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=index,codec_name,time_base,width,height:frame=best_effort_timestamp",
            "-of", "json", path]
    result = json.loads(subprocess.check_output(base))
    stream, = result["streams"]
    ensure(stream == dict(index=0, codec_name=codec, time_base="1/1000", width=w, height=h),
           "unexpected fixture format")
    count = seconds * fps
    ensure([int(f["best_effort_timestamp"]) for f in result["frames"]] ==
           [n * 1000 // fps for n in range(count)], "unexpected fixture clock")
    # Precompute one independent pixel oracle outside timed requests for MCP regressions.
    first = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", path,
                                    "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    ensure(len(first) == w*h*3, "invalid first frame")
    return path, dict(first_sha256_rgb=sha256(first).hexdigest(), name=name, seconds=seconds, fps=fps, frame_count=count,
                      source=digest(path), source_bytes=path.stat().st_size, **stream)
